"""Resumable, pausable download queue engine powered by official huggingface_hub."""

from __future__ import annotations

import os
import shutil
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable

import huggingface_hub.constants as hf_constants
import huggingface_hub.file_download as hf_fd
from huggingface_hub import hf_hub_download
from huggingface_hub.utils._xet import abort_xet_session

from .hf_service import RepoFileInfo, format_hf_error

# Use 1 MB HTTP chunks instead of 10 MB so progress bars are smooth and Pause/Cancel responds in <0.1s
hf_constants.DOWNLOAD_CHUNK_SIZE = 1024 * 1024


class JobStatus(str, Enum):
    QUEUED = "Queued"
    DOWNLOADING = "Downloading"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


class JobPausedException(BaseException):
    """Internal control-flow exception raised when a user pauses an active download."""


class JobCancelledException(BaseException):
    """Internal control-flow exception raised when a user cancels an active download."""


@dataclass
class FileDownloadState:
    """Per-file progress and status within a DownloadJob."""

    rfilename: str
    size: int
    bytes_downloaded: int = 0
    status: str = "Pending"  # Pending, Downloading, Completed, Paused, Failed, Cancelled
    local_path: str | None = None
    error: str | None = None
    force_download: bool = False
    _partial_reset_done: bool = field(default=False, repr=False)
    _incomplete_path: str | None = field(default=None, repr=False)

    @property
    def progress_ratio(self) -> float:
        if self.status == "Completed":
            return 1.0
        if self.size <= 0:
            return 0.0
        return min(1.0, max(0.0, self.bytes_downloaded / self.size))


@dataclass
class DownloadJob:
    """Represents a queued or active download batch for a repository."""

    job_id: str
    repo_id: str
    repo_type: str  # "model" or "dataset"
    revision: str
    save_mode: str  # "local_dir" or "hf_cache"
    target_dir: str
    files: list[FileDownloadState]
    clean_cache_on_complete: bool = False
    use_xet: bool = False
    force_download: bool = False
    status: JobStatus = JobStatus.QUEUED
    current_file: str | None = None
    speed_bps: float = 0.0
    eta_seconds: float | None = None
    error_message: str | None = None
    created_at: float = field(default_factory=time.time)

    # Internal synchronization flags
    _pause_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    @property
    def total_bytes(self) -> int:
        return sum(max(0, f.size) for f in self.files)

    @property
    def downloaded_bytes(self) -> int:
        total = 0
        for f in self.files:
            if f.status == "Completed" and f.size > 0:
                total += f.size
            else:
                total += max(0, f.bytes_downloaded)
        return total

    @property
    def completed_files_count(self) -> int:
        return sum(1 for f in self.files if f.status == "Completed")

    @property
    def progress_ratio(self) -> float:
        if self.status == JobStatus.COMPLETED:
            return 1.0
        tb = self.total_bytes
        if tb <= 0:
            if not self.files:
                return 0.0
            return self.completed_files_count / len(self.files)
        return min(1.0, max(0.0, self.downloaded_bytes / tb))


# Thread-local context used by our resumable HTTP download hook
_THREAD_LOCAL = threading.local()
_ORIG_DOWNLOAD_TO_TMP_AND_MOVE = hf_fd._download_to_tmp_and_move
_HOOK_LOCK = threading.Lock()
_HOOK_INSTALLED = False


def _resumable_download_to_tmp_and_move(
    incomplete_path: Path,
    destination_path: Path,
    url_to_download: str,
    headers: dict[str, str],
    expected_size: int | None,
    filename: str,
    force_download: bool,
    etag: str | None,
    xet_file_data: Any | None,
    tqdm_class: Any | None = None,
) -> None:
    """Enhanced download helper preserving HTTP Range .incomplete files on Pause/network retry."""
    job: DownloadJob | None = getattr(_THREAD_LOCAL, "job", None)
    if job is None:
        return _ORIG_DOWNLOAD_TO_TMP_AND_MOVE(
            incomplete_path=incomplete_path,
            destination_path=destination_path,
            url_to_download=url_to_download,
            headers=headers,
            expected_size=expected_size,
            filename=filename,
            force_download=force_download,
            etag=etag,
            xet_file_data=xet_file_data,
            tqdm_class=tqdm_class,
        )

    use_xet_now = (
        job.use_xet
        and xet_file_data is not None
        and hf_fd.is_xet_available()
    )
    if use_xet_now:
        # Xet manages its own content-addressed chunk cache on disk for fast resume
        return _ORIG_DOWNLOAD_TO_TMP_AND_MOVE(
            incomplete_path=incomplete_path,
            destination_path=destination_path,
            url_to_download=url_to_download,
            headers=headers,
            expected_size=expected_size,
            filename=filename,
            force_download=force_download,
            etag=etag,
            xet_file_data=xet_file_data,
            tqdm_class=tqdm_class,
        )

    # Resumable HTTP byte-range path using deterministic etag-scoped incomplete_path
    part_path = Path(hf_fd.as_extended_path(incomplete_path))
    dest_ext = Path(hf_fd.as_extended_path(destination_path))
    part_path.parent.mkdir(parents=True, exist_ok=True)
    dest_ext.parent.mkdir(parents=True, exist_ok=True)

    file_state: FileDownloadState | None = getattr(_THREAD_LOCAL, "file_state", None)
    if file_state is not None:
        file_state._incomplete_path = str(part_path)
        if file_state.force_download and not file_state._partial_reset_done:
            part_path.unlink(missing_ok=True)
            file_state._partial_reset_done = True
    elif job.force_download and part_path.exists():
        part_path.unlink(missing_ok=True)

    resume_size = part_path.stat().st_size if part_path.exists() else 0
    if expected_size is not None and resume_size > expected_size:
        part_path.unlink(missing_ok=True)
        resume_size = 0

    if expected_size is not None:
        remaining = max(0, expected_size - resume_size)
        hf_fd._check_disk_space(remaining, part_path.parent)
        hf_fd._check_disk_space(remaining, dest_ext.parent)

    mode = "ab" if resume_size > 0 else "wb"
    try:
        with part_path.open(mode) as f:
            hf_fd.http_get(
                url_to_download,
                f,
                resume_size=resume_size,
                headers=headers,
                expected_size=expected_size,
                displayed_filename=filename,
                tqdm_class=tqdm_class,
            )
        hf_fd._chmod_and_move(part_path, dest_ext)
    except JobCancelledException:
        part_path.unlink(missing_ok=True)
        raise
    except JobPausedException:
        # Keep part_path intact on disk so Resume sends HTTP Range: bytes=<resume_size>-
        raise


def _ensure_resumable_hook_installed() -> None:
    global _HOOK_INSTALLED
    with _HOOK_LOCK:
        if not _HOOK_INSTALLED:
            hf_fd._download_to_tmp_and_move = _resumable_download_to_tmp_and_move
            _HOOK_INSTALLED = True


class SpeedTracker:
    """Rolling window throughput calculator (bytes/sec)."""

    def __init__(self, window_seconds: float = 2.5) -> None:
        self._window = window_seconds
        self._samples: deque[tuple[float, int]] = deque()
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._samples.clear()

    def add_bytes(self, num_bytes: int) -> float:
        if num_bytes <= 0:
            return self.current_speed()
        now = time.monotonic()
        with self._lock:
            self._samples.append((now, num_bytes))
            cutoff = now - self._window
            while self._samples and self._samples[0][0] < cutoff:
                self._samples.popleft()
            return self._compute_unlocked(now)

    def current_speed(self) -> float:
        now = time.monotonic()
        with self._lock:
            cutoff = now - self._window
            while self._samples and self._samples[0][0] < cutoff:
                self._samples.popleft()
            return self._compute_unlocked(now)

    def _compute_unlocked(self, now: float) -> float:
        if not self._samples:
            return 0.0
        total_bytes = sum(b for _, b in self._samples)
        elapsed = max(0.15, now - self._samples[0][0])
        return total_bytes / elapsed


def _make_job_tqdm_class(
    job: DownloadJob,
    file_state: FileDownloadState,
    speed_tracker: SpeedTracker,
    notify_cb: Callable[[bool], None],
) -> type:
    """Build a standalone tqdm-compatible progress reporter for a single file download.

    Note: Deliberately does NOT subclass huggingface_hub.utils.tqdm.tqdm so it is never
    silenced when running in a frozen --windowed GUI app without a console TTY.
    """

    class GuiProgressTqdm:
        def __init__(
            self,
            iterable: Any = None,
            desc: str | None = None,
            total: int | None = None,
            initial: int = 0,
            **kwargs: Any,
        ) -> None:
            self.iterable = iterable
            self.desc = desc or file_state.rfilename
            self.total = total if total is not None else file_state.size
            self.n = int(initial or 0)
            self._saw_transfer_call = False
            self._check_interrupt()
            if self.total and self.total > 0 and file_state.size <= 0:
                file_state.size = int(self.total)
            file_state.bytes_downloaded = self.n
            notify_cb(False)

        def _check_interrupt(self) -> None:
            if job._cancel_event.is_set():
                raise JobCancelledException()
            if job._pause_event.is_set():
                raise JobPausedException()

        @property
        def format_dict(self) -> dict[str, Any]:
            return {"n": self.n, "total": self.total, "rate": speed_tracker.current_speed()}

        def update(self, n: int | float = 1) -> None:
            self._check_interrupt()
            inc = int(n)
            if inc == 0:
                return
            self.n = max(0, self.n + inc)
            if self.total and self.total > 0:
                file_state.bytes_downloaded = min(int(self.total), self.n)
            else:
                file_state.bytes_downloaded = self.n
            if inc > 0 and not self._saw_transfer_call:
                job.speed_bps = speed_tracker.add_bytes(inc)
            self._update_eta()
            notify_cb(False)

        def update_transfer(self, n: int | float = 1) -> None:
            self._check_interrupt()
            inc = int(n)
            self._saw_transfer_call = True
            if inc > 0:
                job.speed_bps = speed_tracker.add_bytes(inc)
                self._update_eta()
                notify_cb(False)

        def _update_eta(self) -> None:
            spd = job.speed_bps
            remaining = max(0, job.total_bytes - job.downloaded_bytes)
            if spd > 100 and remaining > 0:
                job.eta_seconds = remaining / spd
            elif remaining == 0:
                job.eta_seconds = 0.0
            else:
                job.eta_seconds = None

        def set_postfix_str(self, s: str = "", refresh: bool = True) -> None:
            self._check_interrupt()

        def set_transfer_postfix_str(self, s: str = "", refresh: bool = True) -> None:
            self._check_interrupt()

        def set_description(self, desc: str | None = None, refresh: bool = True) -> None:
            self.desc = desc or self.desc

        def refresh(self) -> None:
            self._check_interrupt()

        def close(self) -> None:
            pass

        def __enter__(self) -> GuiProgressTqdm:
            return self

        def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
            self.close()

    return GuiProgressTqdm


class DownloadManager:
    """Thread-safe background queue manager for Hugging Face repo downloads."""

    def __init__(
        self,
        on_job_updated: Callable[[DownloadJob], None] | None = None,
        token_provider: Callable[[], str | None] | None = None,
    ) -> None:
        _ensure_resumable_hook_installed()
        self._on_job_updated = on_job_updated
        self._token_provider = token_provider
        self._jobs: list[DownloadJob] = []
        self._lock = threading.RLock()
        self._wake_event = threading.Event()
        self._shutdown = False
        self._active_job_id: str | None = None
        self._active_uses_xet: bool = False
        self._last_emit_time: float = 0.0

        self._worker = threading.Thread(
            target=self._worker_loop,
            name="HFDownloadQueueWorker",
            daemon=True,
        )
        self._worker.start()

    @property
    def jobs(self) -> list[DownloadJob]:
        with self._lock:
            return list(self._jobs)

    def get_job(self, job_id: str) -> DownloadJob | None:
        with self._lock:
            for job in self._jobs:
                if job.job_id == job_id:
                    return job
            return None

    def enqueue_job(
        self,
        *,
        repo_id: str,
        repo_type: str,
        revision: str,
        files: list[RepoFileInfo],
        save_mode: str,
        target_dir: str | Path,
        clean_cache_on_complete: bool = False,
        use_xet: bool = False,
        force_download: bool = False,
    ) -> DownloadJob:
        if not files:
            raise ValueError("Select at least one file to download.")

        file_states = [
            FileDownloadState(
                rfilename=f.rfilename,
                size=max(0, int(f.size or 0)),
                force_download=force_download,
            )
            for f in files
        ]
        job = DownloadJob(
            job_id=uuid.uuid4().hex[:10],
            repo_id=repo_id,
            repo_type="dataset" if repo_type == "dataset" else "model",
            revision=revision or "main",
            save_mode="hf_cache" if save_mode == "hf_cache" else "local_dir",
            target_dir=str(Path(target_dir).expanduser().resolve()),
            files=file_states,
            clean_cache_on_complete=clean_cache_on_complete,
            use_xet=use_xet,
            force_download=force_download,
            status=JobStatus.QUEUED,
        )
        with self._lock:
            self._jobs.insert(0, job)
        self._emit(job, force=True)
        self._wake_event.set()
        return job

    def pause_job(self, job_id: str) -> None:
        job = self.get_job(job_id)
        if job is None:
            return
        should_emit = False
        abort_xet = False
        with self._lock:
            if job.status == JobStatus.QUEUED:
                job.status = JobStatus.PAUSED
                job.speed_bps = 0.0
                job.eta_seconds = None
                should_emit = True
            elif job.status == JobStatus.DOWNLOADING:
                job._pause_event.set()
                abort_xet = self._active_job_id == job_id and self._active_uses_xet

        if should_emit:
            self._emit(job, force=True)
            return

        if abort_xet:
            try:
                abort_xet_session()
            except Exception:
                pass

    def resume_job(self, job_id: str) -> None:
        job = self.get_job(job_id)
        if job is None:
            return
        with self._lock:
            if job.status not in (JobStatus.PAUSED, JobStatus.FAILED, JobStatus.CANCELLED):
                return
            job._pause_event.clear()
            job._cancel_event.clear()
            job.error_message = None
            for f in job.files:
                if f.status in ("Paused", "Failed", "Cancelled", "Downloading"):
                    f.status = "Pending"
                    f.error = None
            job.status = JobStatus.QUEUED
        self._emit(job, force=True)
        self._wake_event.set()

    def cancel_job(self, job_id: str) -> None:
        job = self.get_job(job_id)
        if job is None:
            return
        should_cleanup_and_emit = False
        abort_xet = False
        with self._lock:
            if job.status in (JobStatus.COMPLETED, JobStatus.CANCELLED):
                return
            if job.status in (JobStatus.QUEUED, JobStatus.PAUSED, JobStatus.FAILED):
                job._cancel_event.set()
                job.status = JobStatus.CANCELLED
                job.speed_bps = 0.0
                job.eta_seconds = None
                for f in job.files:
                    if f.status != "Completed":
                        f.status = "Cancelled"
                        f.bytes_downloaded = 0
                        f._partial_reset_done = False
                should_cleanup_and_emit = True
            else:
                # Active DOWNLOADING job
                job._cancel_event.set()
                abort_xet = self._active_job_id == job_id and self._active_uses_xet

        if should_cleanup_and_emit:
            self._cleanup_incomplete_files(job)
            self._emit(job, force=True)
            return

        if abort_xet:
            try:
                abort_xet_session()
            except Exception:
                pass

    def remove_job(self, job_id: str) -> None:
        job = self.get_job(job_id)
        if job is None:
            return
        if job.status == JobStatus.DOWNLOADING:
            self.cancel_job(job_id)
        with self._lock:
            self._jobs = [j for j in self._jobs if j.job_id != job_id]

    def clear_finished_jobs(self) -> None:
        with self._lock:
            self._jobs = [
                j for j in self._jobs
                if j.status not in (JobStatus.COMPLETED, JobStatus.CANCELLED, JobStatus.FAILED)
            ]

    def shutdown(self, wait_timeout: float = 2.0) -> None:
        self._shutdown = True
        with self._lock:
            active_id = self._active_job_id
        if active_id:
            self.pause_job(active_id)
        self._wake_event.set()
        if (
            self._worker.is_alive()
            and threading.current_thread() is not self._worker
            and wait_timeout > 0
        ):
            self._worker.join(timeout=wait_timeout)

    def _emit(self, job: DownloadJob, *, force: bool = False) -> None:
        if self._on_job_updated is None:
            return
        now = time.monotonic()
        if not force and (now - self._last_emit_time) < 0.08:
            return
        self._last_emit_time = now
        try:
            self._on_job_updated(job)
        except Exception:
            pass

    def _next_queued_job(self) -> DownloadJob | None:
        with self._lock:
            # FIFO order: oldest queued job at the back of self._jobs runs first
            for job in reversed(self._jobs):
                if job.status == JobStatus.QUEUED:
                    return job
            return None

    def _worker_loop(self) -> None:
        while not self._shutdown:
            job = self._next_queued_job()
            if job is None:
                self._wake_event.wait(timeout=0.5)
                self._wake_event.clear()
                continue
            try:
                self._execute_job(job)
            except Exception as exc:
                # Defensive safety net: never allow the queue worker thread to die unexpectedly
                with self._lock:
                    job.status = JobStatus.FAILED
                    job.error_message = str(exc)
                    job.speed_bps = 0.0
                    job.eta_seconds = None
                    self._active_job_id = None
                    self._active_uses_xet = False
                self._emit(job, force=True)

    def _other_job_uses_target_dir(self, job: DownloadJob) -> bool:
        norm_target = os.path.normcase(os.path.normpath(job.target_dir))
        with self._lock:
            for other in self._jobs:
                if other.job_id == job.job_id:
                    continue
                if other.status in (JobStatus.QUEUED, JobStatus.DOWNLOADING, JobStatus.PAUSED):
                    other_norm = os.path.normcase(os.path.normpath(other.target_dir))
                    if other_norm == norm_target:
                        return True
        return False

    def _execute_job(self, job: DownloadJob) -> None:
        with self._lock:
            if job.status != JobStatus.QUEUED:
                return
            job._pause_event.clear()
            job._cancel_event.clear()
            job.status = JobStatus.DOWNLOADING
            job.error_message = None
            job.speed_bps = 0.0
            self._active_job_id = job.job_id
            # Set HF_HUB_DISABLE_XET BEFORE calling is_xet_available() so Xet state matches this job
            hf_constants.HF_HUB_DISABLE_XET = not job.use_xet
            self._active_uses_xet = job.use_xet and hf_fd.is_xet_available()

        self._emit(job, force=True)
        speed_tracker = SpeedTracker()
        token = self._token_provider() if self._token_provider else None
        target_path = Path(job.target_dir)

        _THREAD_LOCAL.job = job
        _THREAD_LOCAL.file_state = None
        try:
            target_path.mkdir(parents=True, exist_ok=True)
            for file_state in job.files:
                if file_state.status == "Completed":
                    continue

                if job._cancel_event.is_set():
                    raise JobCancelledException()
                if job._pause_event.is_set():
                    raise JobPausedException()

                file_state.status = "Downloading"
                file_state.error = None
                job.current_file = file_state.rfilename
                _THREAD_LOCAL.file_state = file_state
                self._emit(job, force=True)

                tqdm_cls = _make_job_tqdm_class(
                    job=job,
                    file_state=file_state,
                    speed_tracker=speed_tracker,
                    notify_cb=lambda force=False: self._emit(job, force=force),
                )

                dl_kwargs: dict[str, Any] = {
                    "repo_id": job.repo_id,
                    "filename": file_state.rfilename,
                    "repo_type": job.repo_type,
                    "revision": job.revision,
                    "token": token,
                    "force_download": file_state.force_download,
                    "tqdm_class": tqdm_cls,
                }
                if job.save_mode == "hf_cache":
                    dl_kwargs["cache_dir"] = target_path
                else:
                    dl_kwargs["local_dir"] = target_path

                try:
                    downloaded_path = hf_hub_download(**dl_kwargs)
                except BaseException as exc:
                    # Check if pause/cancel triggered Xet Rust abort exception
                    if job._cancel_event.is_set() or isinstance(exc, JobCancelledException):
                        raise JobCancelledException() from exc
                    if job._pause_event.is_set() or isinstance(exc, JobPausedException):
                        raise JobPausedException() from exc
                    file_state.status = "Failed"
                    file_state.error = format_hf_error(exc, job.repo_id)
                    raise

                file_state.local_path = str(downloaded_path)
                if file_state.size <= 0 and os.path.exists(downloaded_path):
                    file_state.size = os.path.getsize(downloaded_path)
                file_state.bytes_downloaded = file_state.size
                file_state.status = "Completed"
                file_state.force_download = False
                file_state._incomplete_path = None
                self._emit(job, force=True)

            # All files completed! Only remove .cache/huggingface (never unrelated user files in .cache)
            # and skip cleanup if another paused/queued job shares the same destination folder.
            if (
                job.save_mode == "local_dir"
                and job.clean_cache_on_complete
                and not self._other_job_uses_target_dir(job)
            ):
                hf_cache_meta = target_path / ".cache" / "huggingface"
                if hf_cache_meta.exists():
                    shutil.rmtree(hf_cache_meta, ignore_errors=True)
                parent_cache = target_path / ".cache"
                if parent_cache.exists():
                    try:
                        parent_cache.rmdir()  # Only removes .cache if completely empty
                    except OSError:
                        pass

            with self._lock:
                job.status = JobStatus.COMPLETED
                job.current_file = None
                job.speed_bps = 0.0
                job.eta_seconds = 0.0
            self._emit(job, force=True)

        except JobPausedException:
            with self._lock:
                job.status = JobStatus.PAUSED
                job.speed_bps = 0.0
                job.eta_seconds = None
                for f in job.files:
                    if f.status == "Downloading":
                        f.status = "Paused"
            self._emit(job, force=True)

        except JobCancelledException:
            with self._lock:
                job.status = JobStatus.CANCELLED
                job.current_file = None
                job.speed_bps = 0.0
                job.eta_seconds = None
                for f in job.files:
                    if f.status != "Completed":
                        f.status = "Cancelled"
                        f.bytes_downloaded = 0
                        f._partial_reset_done = False
            self._cleanup_incomplete_files(job)
            self._emit(job, force=True)

        except Exception as exc:
            friendly = format_hf_error(exc, job.repo_id)
            with self._lock:
                job.status = JobStatus.FAILED
                job.error_message = friendly
                job.speed_bps = 0.0
                job.eta_seconds = None
            self._emit(job, force=True)

        finally:
            _THREAD_LOCAL.job = None
            _THREAD_LOCAL.file_state = None
            with self._lock:
                self._active_job_id = None
                self._active_uses_xet = False

    @staticmethod
    def _cleanup_incomplete_files(job: DownloadJob) -> None:
        """Remove leftover .incomplete files belonging specifically to this cancelled job."""
        try:
            for f in job.files:
                if f.status == "Completed":
                    continue
                if f._incomplete_path:
                    Path(f._incomplete_path).unlink(missing_ok=True)
                    f._incomplete_path = None

            target = Path(job.target_dir)
            dl_cache = target / ".cache" / "huggingface" / "download"
            if not dl_cache.exists():
                return
            for f in job.files:
                if f.status == "Completed":
                    continue
                rel = Path(f.rfilename)
                search_dir = dl_cache / rel.parent
                if not search_dir.exists():
                    continue
                prefix = f"{rel.name}."
                for candidate in search_dir.iterdir():
                    if candidate.is_file() and candidate.name.startswith(prefix) and candidate.name.endswith(".incomplete"):
                        candidate.unlink(missing_ok=True)
        except Exception:
            pass
