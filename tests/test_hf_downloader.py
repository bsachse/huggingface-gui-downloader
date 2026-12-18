"""Automated test suite for HF Hub Downloader parser, config, API service, and download engine."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from hf_downloader.config import AppConfig
from hf_downloader.downloader import DownloadManager, JobStatus
from hf_downloader.hf_service import HuggingFaceService, RepoFileInfo
from hf_downloader.parser import format_bytes, format_count, format_eta, format_speed, parse_hf_input


# ----------------------------------------------------------------------
# Parser & Formatting Tests
# ----------------------------------------------------------------------
def test_parse_plain_repo_ids() -> None:
    p = parse_hf_input("bartowski/Llama-3.2-1B-Instruct-GGUF")
    assert p.repo_id == "bartowski/Llama-3.2-1B-Instruct-GGUF"
    assert p.repo_type == "model"
    assert p.revision is None

    p_rev = parse_hf_input("Qwen/Qwen2.5-0.5B@fp16")
    assert p_rev.repo_id == "Qwen/Qwen2.5-0.5B"
    assert p_rev.revision == "fp16"

    p_ds = parse_hf_input("datasets/fka/awesome-chatgpt-prompts")
    assert p_ds.repo_id == "fka/awesome-chatgpt-prompts"
    assert p_ds.repo_type == "dataset"

    p_root = parse_hf_input("gpt2")
    assert p_root.repo_id == "gpt2"
    assert p_root.repo_type == "model"


def test_parse_browser_urls() -> None:
    p_blob = parse_hf_input(
        "https://huggingface.co/bartowski/Llama-3.2-1B-Instruct-GGUF/blob/main/Llama-3.2-1B-Instruct-Q4_K_M.gguf"
    )
    assert p_blob.repo_id == "bartowski/Llama-3.2-1B-Instruct-GGUF"
    assert p_blob.repo_type == "model"
    assert p_blob.revision == "main"
    assert p_blob.preselected_file == "Llama-3.2-1B-Instruct-Q4_K_M.gguf"

    p_ds_tree = parse_hf_input(
        "https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu/tree/main/sample/10BT"
    )
    assert p_ds_tree.repo_id == "HuggingFaceFW/fineweb-edu"
    assert p_ds_tree.repo_type == "dataset"
    assert p_ds_tree.revision == "main"
    assert p_ds_tree.include_pattern == "sample/10BT"


def test_parse_hf_uri_and_cli_commands() -> None:
    p_uri = parse_hf_input("hf://datasets/fka/awesome-chatgpt-prompts@main/prompts.csv")
    assert p_uri.repo_id == "fka/awesome-chatgpt-prompts"
    assert p_uri.repo_type == "dataset"
    assert p_uri.revision == "main"
    assert p_uri.preselected_file == "prompts.csv"

    p_cli = parse_hf_input(
        'huggingface-cli download bartowski/Llama-3.2-1B-Instruct-GGUF --include "*Q4_K_M.gguf" --revision main --local-dir ./models'
    )
    assert p_cli.repo_id == "bartowski/Llama-3.2-1B-Instruct-GGUF"
    assert p_cli.repo_type == "model"
    assert p_cli.revision == "main"
    assert p_cli.include_pattern == "*Q4_K_M.gguf"

    p_hf_cli = parse_hf_input("hf download allenai/c4 --repo-type dataset")
    assert p_hf_cli.repo_id == "allenai/c4"
    assert p_hf_cli.repo_type == "dataset"

    # CLI command wrapping a dataset URL without --repo-type must preserve dataset type
    p_cli_url = parse_hf_input("hf download https://huggingface.co/datasets/allenai/c4")
    assert p_cli_url.repo_id == "allenai/c4"
    assert p_cli_url.repo_type == "dataset"


def test_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        parse_hf_input("   ")
    with pytest.raises(ValueError):
        parse_hf_input("https://huggingface.co/spaces/gradio/hello_world")


def test_format_helpers() -> None:
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1.00 KB"
    assert format_bytes(5 * 1024**3) == "5.00 GB"
    assert format_speed(10 * 1024**2) == "10.0 MB/s"
    assert format_speed(0) == "--"
    assert format_eta(45) == "45s"
    assert format_eta(125) == "2m 05s"
    assert format_count(1_500_000) == "1.5M"


# ----------------------------------------------------------------------
# Config Persistence & Destination Path Tests
# ----------------------------------------------------------------------
def test_config_token_privacy_and_target_resolution(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    cfg = AppConfig(download_dir=str(tmp_path / "Models"))

    # Subfolder mode
    assert cfg.resolve_target_dir("bartowski/Llama-3-GGUF") == tmp_path / "Models" / "Llama-3-GGUF"
    cfg.include_owner_in_subfolder = True
    assert cfg.resolve_target_dir("bartowski/Llama-3-GGUF") == tmp_path / "Models" / "bartowski--Llama-3-GGUF"
    cfg.create_repo_subfolder = False
    assert cfg.resolve_target_dir("bartowski/Llama-3-GGUF") == tmp_path / "Models"
    cfg.save_mode = "hf_cache"
    assert cfg.resolve_target_dir("bartowski/Llama-3-GGUF") == tmp_path / "Models"

    # Session-only token must NOT be persisted to disk
    cfg.set_token("hf_secret_session_only", remember=False)
    assert cfg.get_effective_token() == "hf_secret_session_only"
    cfg.save(cfg_file)
    saved_raw = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert saved_raw["saved_token"] == ""

    # Remembered token persists cleanly and atomically (no leftover .tmp files)
    cfg.set_token("hf_remembered_tok", remember=True)
    cfg.save(cfg_file)
    assert not list(tmp_path.glob("*.tmp"))
    reloaded = AppConfig.load(cfg_file)
    assert reloaded.remember_token is True
    assert reloaded.get_effective_token() == "hf_remembered_tok"


def test_clear_token_overrides_system_hf_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import huggingface_hub

    monkeypatch.setattr(huggingface_hub, "get_token", lambda: "hf_system_cli_token")
    cfg = AppConfig()
    assert cfg.is_using_system_token() is True
    assert cfg.get_effective_token() == "hf_system_cli_token"

    # Explicitly clearing the token must suppress system fallback even after reload
    cfg.set_token("", remember=False)
    assert cfg.ignore_system_token is True
    assert cfg.get_effective_token() is None

    cfg_path = tmp_path / "cfg.json"
    cfg.save(cfg_path)
    reloaded = AppConfig.load(cfg_path)
    assert reloaded.ignore_system_token is True
    assert reloaded.get_effective_token() is None


def test_worker_survives_invalid_target_dir_and_processes_next_job(tmp_path: Path) -> None:
    mgr = DownloadManager()
    try:
        # Passing an existing regular file as target_dir forces mkdir() to raise FileExistsError
        blocker_file = tmp_path / "not_a_directory"
        blocker_file.write_text("blocker", encoding="utf-8")

        bad_job = mgr.enqueue_job(
            repo_id="hf-internal-testing/tiny-random-gpt2",
            repo_type="model",
            revision="main",
            files=[RepoFileInfo(rfilename="config.json", size=807)],
            save_mode="local_dir",
            target_dir=blocker_file,
            use_xet=False,
        )
        deadline = time.time() + 10
        while time.time() < deadline and bad_job.status not in (JobStatus.FAILED, JobStatus.COMPLETED):
            time.sleep(0.05)

        assert bad_job.status == JobStatus.FAILED
        assert bad_job.error_message

        # Worker thread must still be alive and handle a subsequent valid job
        good_dir = tmp_path / "valid_dir"
        good_job = mgr.enqueue_job(
            repo_id="hf-internal-testing/tiny-random-gpt2",
            repo_type="model",
            revision="main",
            files=[RepoFileInfo(rfilename="config.json", size=807)],
            save_mode="local_dir",
            target_dir=good_dir,
            use_xet=False,
        )
        deadline = time.time() + 20
        while time.time() < deadline and good_job.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            time.sleep(0.05)

        assert good_job.status == JobStatus.COMPLETED, f"Worker did not recover: {good_job.error_message}"
        assert (good_dir / "config.json").is_file()
    finally:
        mgr.shutdown()


def test_pause_resume_preserves_partial_even_with_force_download(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import huggingface_hub.file_download as hf_fd
    from hf_downloader.downloader import JobPausedException

    observed_resume_sizes: list[int] = []
    full_payload = b"A" * 1024

    def fake_http_get(
        url: str,
        temp_file,
        *,
        resume_size: int = 0,
        headers=None,
        expected_size=None,
        displayed_filename=None,
        tqdm_class=None,
        **kwargs,
    ) -> None:
        observed_resume_sizes.append(resume_size)
        if resume_size == 0:
            temp_file.write(full_payload[:512])
            temp_file.flush()
            raise JobPausedException()
        temp_file.write(full_payload[resume_size:])
        temp_file.flush()

    def fake_hf_hub_download(
        *,
        repo_id: str,
        filename: str,
        local_dir: Path,
        force_download: bool = False,
        tqdm_class=None,
        **kwargs,
    ) -> str:
        inc = Path(local_dir) / ".cache" / "huggingface" / "download" / f"{filename}.etag123.incomplete"
        dest = Path(local_dir) / filename
        hf_fd._download_to_tmp_and_move(
            incomplete_path=inc,
            destination_path=dest,
            url_to_download="https://example.invalid/file",
            headers={},
            expected_size=len(full_payload),
            filename=filename,
            force_download=force_download,
            etag="etag123",
            xet_file_data=None,
            tqdm_class=tqdm_class,
        )
        return str(dest)

    monkeypatch.setattr(hf_fd, "http_get", fake_http_get)
    import hf_downloader.downloader as dl_mod

    monkeypatch.setattr(dl_mod, "hf_hub_download", fake_hf_hub_download)

    mgr = DownloadManager()
    try:
        out_dir = tmp_path / "resume_out"
        job = mgr.enqueue_job(
            repo_id="org/repo",
            repo_type="model",
            revision="main",
            files=[RepoFileInfo(rfilename="weights.bin", size=len(full_payload))],
            save_mode="local_dir",
            target_dir=out_dir,
            force_download=True,
            use_xet=False,
        )

        deadline = time.time() + 10
        while time.time() < deadline and job.status != JobStatus.PAUSED:
            time.sleep(0.05)
        assert job.status == JobStatus.PAUSED

        mgr.resume_job(job.job_id)
        deadline = time.time() + 10
        while time.time() < deadline and job.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            time.sleep(0.05)

        assert job.status == JobStatus.COMPLETED, f"Resume failed: {job.error_message}"
        assert observed_resume_sizes == [0, 512]
        assert (out_dir / "weights.bin").read_bytes() == full_payload
    finally:
        mgr.shutdown()


def test_clean_cache_and_cancel_isolation_in_shared_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import hf_downloader.downloader as dl_mod

    # Prevent fake repo jobs from attempting live network requests in this unit test
    def fake_dl(*, filename: str, local_dir: Path, **kwargs) -> str:
        dest = Path(local_dir) / filename
        dest.write_bytes(b"ok")
        return str(dest)

    monkeypatch.setattr(dl_mod, "hf_hub_download", fake_dl)

    mgr = DownloadManager()
    try:
        shared = tmp_path / "shared_models"
        dl_cache = shared / ".cache" / "huggingface" / "download"
        other_cache = shared / ".cache" / "unrelated_tool"
        dl_cache.mkdir(parents=True, exist_ok=True)
        other_cache.mkdir(parents=True, exist_ok=True)

        # Unrelated tool cache must never be deleted
        keep_tool_file = other_cache / "keep.txt"
        keep_tool_file.write_text("do not delete", encoding="utf-8")

        # Simulate Job A paused with its own .incomplete file
        paused_part = dl_cache / "modelA.gguf.etagA.incomplete"
        paused_part.write_bytes(b"partial-A")
        cancel_part = dl_cache / "modelB.gguf.etagB.incomplete"
        cancel_part.write_bytes(b"partial-B")

        from hf_downloader.downloader import DownloadJob, FileDownloadState

        job_a = DownloadJob(
            job_id="job-a",
            repo_id="org/a",
            repo_type="model",
            revision="main",
            save_mode="local_dir",
            target_dir=str(shared.resolve()),
            files=[FileDownloadState(rfilename="modelA.gguf", size=100, status="Paused")],
            status=JobStatus.PAUSED,
        )
        job_b = DownloadJob(
            job_id="job-b",
            repo_id="org/b",
            repo_type="model",
            revision="main",
            save_mode="local_dir",
            target_dir=str(shared.resolve()),
            files=[FileDownloadState(rfilename="modelB.gguf", size=100, status="Paused")],
            status=JobStatus.PAUSED,
        )
        with mgr._lock:
            mgr._jobs.extend([job_a, job_b])

        mgr.cancel_job(job_b.job_id)

        # Cancelling Job B must delete modelB's partial, NOT modelA's partial or unrelated cache
        assert not cancel_part.exists()
        assert paused_part.exists()
        assert keep_tool_file.exists()

        # Job C completes with clean_cache_on_complete=True while Job A is still paused in same folder:
        # must NOT wipe .cache/huggingface while Job A is paused!
        job_c = mgr.enqueue_job(
            repo_id="org/c",
            repo_type="model",
            revision="main",
            files=[RepoFileInfo(rfilename="readme.txt", size=2)],
            save_mode="local_dir",
            target_dir=shared,
            clean_cache_on_complete=True,
        )
        deadline = time.time() + 10
        while time.time() < deadline and job_c.status != JobStatus.COMPLETED:
            time.sleep(0.05)
        assert job_c.status == JobStatus.COMPLETED
        assert paused_part.exists()
        assert keep_tool_file.exists()

        # Once Job A is no longer paused, completing Job D with clean_cache_on_complete=True
        # removes .cache/huggingface ONLY and keeps .cache/unrelated_tool/keep.txt intact!
        mgr.cancel_job(job_a.job_id)
        job_d = mgr.enqueue_job(
            repo_id="org/d",
            repo_type="model",
            revision="main",
            files=[RepoFileInfo(rfilename="config.json", size=2)],
            save_mode="local_dir",
            target_dir=shared,
            clean_cache_on_complete=True,
        )
        deadline = time.time() + 10
        while time.time() < deadline and job_d.status != JobStatus.COMPLETED:
            time.sleep(0.05)
        assert job_d.status == JobStatus.COMPLETED
        assert not (shared / ".cache" / "huggingface").exists()
        assert keep_tool_file.exists()
    finally:
        mgr.shutdown()


# ----------------------------------------------------------------------
# Live Hugging Face Hub & Real End-to-End Download Tests
# ----------------------------------------------------------------------
def test_live_hf_service_search_and_type_fallback() -> None:
    svc = HuggingFaceService()
    models = svc.search_repos(query="tiny-random-gpt2", repo_type="model", limit=5)
    assert len(models) >= 1

    # Pass wrong repo_type="dataset" on a model repo to test automatic fallback
    details = svc.fetch_repo_details(
        repo_id="hf-internal-testing/tiny-random-gpt2",
        repo_type="dataset",
        allow_type_fallback=True,
    )
    assert details.repo_type == "model"
    assert details.repo_id == "hf-internal-testing/tiny-random-gpt2"
    assert any(f.rfilename == "config.json" for f in details.files)


def test_real_download_clean_local_folder_and_cache(tmp_path: Path) -> None:
    updates: list[JobStatus] = []
    mgr = DownloadManager(on_job_updated=lambda j: updates.append(j.status))
    try:
        clean_dir = tmp_path / "clean_out"
        files = [
            RepoFileInfo(rfilename="config.json", size=807),
            RepoFileInfo(rfilename="model.safetensors", size=453864, is_lfs=True),
        ]
        job = mgr.enqueue_job(
            repo_id="hf-internal-testing/tiny-random-gpt2",
            repo_type="model",
            revision="main",
            files=files,
            save_mode="local_dir",
            target_dir=clean_dir,
            clean_cache_on_complete=True,
            use_xet=False,
        )

        deadline = time.time() + 30
        while time.time() < deadline and job.status not in (
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.CANCELLED,
        ):
            time.sleep(0.1)

        assert job.status == JobStatus.COMPLETED, f"Job failed: {job.error_message}"
        assert (clean_dir / "config.json").is_file()
        assert not (clean_dir / "config.json").is_symlink()
        assert (clean_dir / "model.safetensors").is_file()
        assert (clean_dir / "model.safetensors").stat().st_size == 453864
        # Verify clean_cache_on_complete removed .cache folder
        assert not (clean_dir / ".cache").exists()
        assert JobStatus.COMPLETED in updates

        # Also test non-Xet HTTP path into HF Cache mode
        hf_cache_dir = tmp_path / "custom_hf_cache"
        job2 = mgr.enqueue_job(
            repo_id="hf-internal-testing/tiny-random-gpt2",
            repo_type="model",
            revision="main",
            files=[RepoFileInfo(rfilename="config.json", size=807)],
            save_mode="hf_cache",
            target_dir=hf_cache_dir,
            use_xet=False,
        )
        deadline = time.time() + 20
        while time.time() < deadline and job2.status not in (
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.CANCELLED,
        ):
            time.sleep(0.1)

        assert job2.status == JobStatus.COMPLETED, f"Cache job failed: {job2.error_message}"
        assert job2.files[0].local_path is not None
        assert Path(job2.files[0].local_path).is_file()
    finally:
        mgr.shutdown()


# ----------------------------------------------------------------------
# GitHub Releases Update Checker & SHA-256 Self-Updater Tests
# ----------------------------------------------------------------------
def test_updater_version_comparison_and_sha256_swap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import hashlib
    from contextlib import contextmanager
    import hf_downloader.updater as up

    assert up.is_newer_version("v1.0.1", "1.0.0") is True
    assert up.is_newer_version("v2.0.0", "1.9.9") is True
    assert up.is_newer_version("v1.0.0", "1.0.0") is False
    assert up.is_newer_version("0.9.5", "1.0.0") is False

    # Build a fake valid PE payload (>= 1024 bytes starting with b"MZ")
    new_exe_bytes = b"MZ" + (b"\x90" * 2048)
    valid_sha256 = hashlib.sha256(new_exe_bytes).hexdigest()

    exe_url = "https://github.com/bsachse/huggingface-gui-downloader/releases/download/v1.1.0/HFHubDownloader.exe"
    sha_url = "https://github.com/bsachse/huggingface-gui-downloader/releases/download/v1.1.0/HFHubDownloader.exe.sha256"

    class FakeResp:
        def __init__(self, status_code: int = 200, json_data=None, text: str = "", body: bytes = b"") -> None:
            self.status_code = status_code
            self._json = json_data
            self.text = text
            self._body = body
            self.headers = {"Content-Length": str(len(body))}

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self):
            return self._json

        def iter_bytes(self, chunk_size: int = 65536):
            for idx in range(0, len(self._body), chunk_size):
                yield self._body[idx : idx + chunk_size]

    sha_response_text = f"{valid_sha256}  HFHubDownloader.exe\n"

    def fake_get(url: str, **kwargs):
        if url == up.LATEST_RELEASE_API_URL:
            return FakeResp(
                200,
                json_data={
                    "tag_name": "v1.1.0",
                    "html_url": "https://github.com/bsachse/huggingface-gui-downloader/releases/tag/v1.1.0",
                    "body": "### What's New\n- Faster downloads",
                    "published_at": "2026-12-18T12:00:00Z",
                    "assets": [
                        {"name": "HFHubDownloader.exe", "browser_download_url": exe_url, "size": len(new_exe_bytes)},
                        {"name": "HFHubDownloader.exe.sha256", "browser_download_url": sha_url, "size": 86},
                    ],
                },
            )
        if url == sha_url:
            return FakeResp(200, text=sha_response_text)
        raise AssertionError(f"Unexpected URL: {url}")

    @contextmanager
    def fake_stream(method: str, url: str, **kwargs):
        assert method == "GET" and url == exe_url
        yield FakeResp(200, body=new_exe_bytes)

    monkeypatch.setattr(up.httpx2, "get", fake_get)
    monkeypatch.setattr(up.httpx2, "stream", fake_stream)

    info = up.check_for_updates(current_version="1.0.0", target_platform="win32")
    assert info.update_available is True
    assert info.latest_version == "1.1.0"
    assert info.exe_url == exe_url
    assert info.sha256_url == sha_url

    # 1. Tampered SHA-256 must abort and leave existing .exe untouched
    target_exe = tmp_path / "HFHubDownloader.exe"
    original_bytes = b"MZ" + b"ORIGINAL_V1"
    target_exe.write_bytes(original_bytes)

    sha_response_text = ("0" * 64) + "  HFHubDownloader.exe\n"
    with pytest.raises(ValueError, match="SHA-256"):
        up.apply_self_update(info, target_exe=target_exe)
    assert target_exe.read_bytes() == original_bytes
    assert not (tmp_path / "HFHubDownloader.exe.download").exists()

    # 2. Matching SHA-256 swaps atomically and cleanup_old_executable removes .old
    sha_response_text = f"{valid_sha256}  HFHubDownloader.exe\n"
    swapped = up.apply_self_update(info, target_exe=target_exe)
    assert swapped == target_exe
    assert target_exe.read_bytes() == new_exe_bytes
    old_backup = tmp_path / "HFHubDownloader.exe.old"
    assert old_backup.read_bytes() == original_bytes

    up.cleanup_old_executable(target_exe)
    assert not old_backup.exists()


def test_theme_mode_persistence_and_semantic_colors(tmp_path: Path) -> None:
    from hf_downloader.theme import get_semantic_colors, normalize_theme_mode

    assert normalize_theme_mode(None) == "dark"
    assert normalize_theme_mode("LIGHT") == "light"
    assert normalize_theme_mode("invalid") == "dark"
    assert get_semantic_colors("light")["info"] != get_semantic_colors("dark")["info"]

    cfg_path = tmp_path / "theme_cfg.json"
    cfg = AppConfig(theme_mode="light")
    cfg.save(cfg_path)
    reloaded = AppConfig.load(cfg_path)
    assert reloaded.theme_mode == "light"


def test_macos_config_resolution_and_verified_dmg_download(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import hashlib
    from contextlib import contextmanager
    from hf_downloader.config import CONFIG_FILENAME, resolve_config_path
    import hf_downloader.updater as up

    # 1. On macOS without an existing portable file next to .app, use ~/Library/Application Support
    fake_home = tmp_path / "mac_home"
    fake_app_parent = tmp_path / "Applications"
    fake_app_parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    resolved_mac = resolve_config_path(
        platform_override="darwin",
        exe_dir_override=fake_app_parent,
    )
    assert resolved_mac == fake_home / "Library" / "Application Support" / "HFHubDownloader" / CONFIG_FILENAME

    # If user explicitly placed hf_downloader_config.json next to .app on a writable USB drive, honor it
    usb_dir = tmp_path / "usb_drive"
    usb_dir.mkdir(parents=True, exist_ok=True)
    portable_cfg = usb_dir / CONFIG_FILENAME
    portable_cfg.write_text("{}", encoding="utf-8")
    assert resolve_config_path(platform_override="darwin", exe_dir_override=usb_dir) == portable_cfg

    # 2. macOS update check selects the .dmg asset and verifies SHA-256 before saving
    dmg_bytes = b"DMG_PAYLOAD_" * 200
    dmg_sha = hashlib.sha256(dmg_bytes).hexdigest()
    exe_url = "https://github.com/bsachse/huggingface-gui-downloader/releases/download/v1.2.0/HFHubDownloader.exe"
    dmg_url = "https://github.com/bsachse/huggingface-gui-downloader/releases/download/v1.2.0/HuggingFaceGUI-macOS-arm64.dmg"
    dmg_sha_url = dmg_url + ".sha256"

    class FakeResp:
        def __init__(self, status_code: int = 200, json_data=None, text: str = "", body: bytes = b"") -> None:
            self.status_code = status_code
            self._json = json_data
            self.text = text
            self.headers = {"Content-Length": str(len(body))}
            self._body = body

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self):
            return self._json

        def iter_bytes(self, chunk_size: int = 65536):
            yield self._body

    expected_sha_text = f"{dmg_sha}  HuggingFaceGUI-macOS-arm64.dmg\n"

    def fake_get(url: str, **kwargs):
        if url == up.LATEST_RELEASE_API_URL:
            return FakeResp(
                200,
                json_data={
                    "tag_name": "v1.2.0",
                    "html_url": "https://github.com/bsachse/huggingface-gui-downloader/releases/tag/v1.2.0",
                    "body": "macOS + Windows release",
                    "published_at": "2026-12-18T14:00:00Z",
                    "assets": [
                        {"name": "HFHubDownloader.exe", "browser_download_url": exe_url, "size": 50000000},
                        {"name": "HuggingFaceGUI-macOS-arm64.dmg", "browser_download_url": dmg_url, "size": len(dmg_bytes)},
                        {"name": "HuggingFaceGUI-macOS-arm64.dmg.sha256", "browser_download_url": dmg_sha_url, "size": 96},
                    ],
                },
            )
        if url == dmg_sha_url:
            return FakeResp(200, text=expected_sha_text)
        raise AssertionError(f"Unexpected URL: {url}")

    @contextmanager
    def fake_stream(method: str, url: str, **kwargs):
        assert method == "GET" and url == dmg_url
        yield FakeResp(200, body=dmg_bytes)

    monkeypatch.setattr(up.httpx2, "get", fake_get)
    monkeypatch.setattr(up.httpx2, "stream", fake_stream)

    mac_info = up.check_for_updates(current_version="1.0.0", target_platform="darwin")
    assert mac_info.update_available is True
    assert mac_info.exe_url == dmg_url
    assert mac_info.asset_name == "HuggingFaceGUI-macOS-arm64.dmg"

    dl_dir = tmp_path / "Downloads"
    # Tampered checksum must abort
    expected_sha_text = ("f" * 64) + "  HuggingFaceGUI-macOS-arm64.dmg\n"
    with pytest.raises(ValueError, match="SHA-256"):
        up.download_verified_mac_update(mac_info, dest_dir=dl_dir)
    assert not (dl_dir / "HuggingFaceGUI-macOS-arm64.dmg").exists()

    # Valid checksum saves DMG cleanly
    expected_sha_text = f"{dmg_sha}  HuggingFaceGUI-macOS-arm64.dmg\n"
    saved_dmg = up.download_verified_mac_update(mac_info, dest_dir=dl_dir)
    assert saved_dmg.is_file()
    assert saved_dmg.read_bytes() == dmg_bytes
