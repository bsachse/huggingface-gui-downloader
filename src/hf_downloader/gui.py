"""PySide6 desktop GUI for searching, inspecting, and downloading Hugging Face models and datasets."""

from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
import sys
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, QPoint, QRunnable, QSize, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __app_name__, __version__
from .config import AppConfig, resolve_config_path
from .downloader import DownloadJob, DownloadManager, FileDownloadState, JobStatus
from .hf_service import (
    HuggingFaceService,
    RepoDetails,
    RepoFileInfo,
    RepoSearchResult,
    TokenStatus,
    format_hf_error,
)
from .icon import create_app_icon
from .parser import ParsedRepoInput, format_bytes, format_count, format_eta, format_speed, parse_hf_input
from .theme import (
    DARK_STYLESHEET,
    LIGHT_STYLESHEET,
    apply_dark_palette,
    apply_light_palette,
    apply_theme,
    get_semantic_colors,
    normalize_theme_mode,
)
from .updater import (
    RELEASES_PAGE_URL,
    UpdateInfo,
    apply_self_update,
    check_for_updates,
    cleanup_old_executable,
    download_verified_mac_update,
)


SORT_NUMERIC_ROLE = Qt.ItemDataRole.UserRole + 1
PAYLOAD_ROLE = Qt.ItemDataRole.UserRole + 2


class SortableTreeItem(QTreeWidgetItem):
    """QTreeWidgetItem supporting numeric sorting via SORT_NUMERIC_ROLE."""

    def __lt__(self, other: QTreeWidgetItem) -> bool:
        tree = self.treeWidget()
        col = tree.sortColumn() if tree is not None else 0
        my_val = self.data(col, SORT_NUMERIC_ROLE)
        other_val = other.data(col, SORT_NUMERIC_ROLE)
        if isinstance(my_val, (int, float)) and isinstance(other_val, (int, float)):
            return my_val < other_val
        return self.text(col).lower() < other.text(col).lower()


class _WorkerSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


class AsyncCall(QRunnable):
    """Background task runner communicating back to the main Qt thread via signals."""

    def __init__(self, fn: Callable[[], Any], repo_id: str | None = None) -> None:
        super().__init__()
        self.setAutoDelete(False)
        self._fn = fn
        self._repo_id = repo_id
        self.signals = _WorkerSignals()

    def run(self) -> None:
        try:
            result = self._fn()
            self.signals.succeeded.emit(result)
        except Exception as exc:
            friendly = format_hf_error(exc, repo_id=self._repo_id)
            if not friendly:
                friendly = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            self.signals.failed.emit(friendly)
        finally:
            self.signals.finished.emit()


class TokenDialog(QDialog):
    """Dialog for configuring and verifying a Hugging Face access token."""

    def __init__(
        self,
        parent: QWidget,
        config: AppConfig,
        hf_service: HuggingFaceService,
        run_async: Callable[..., None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hugging Face Access Token")
        self.setMinimumWidth(520)
        self._config = config
        self._hf_service = hf_service
        self._run_async = run_async
        self._closed = False
        self._verify_req_id = 0
        self.verified_status: TokenStatus | None = None
        self.verified_token: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel("Hugging Face Access Token (Optional)")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        desc = QLabel(
            "Public models and datasets work without a token. Add a Read token (starts with hf_...) "
            "to download gated repositories (like Llama, Gemma, Flux) or private repos."
        )
        desc.setWordWrap(True)
        desc.setObjectName("MutedLabel")
        layout.addWidget(desc)

        input_row = QHBoxLayout()
        self.token_edit = QLineEdit()
        self.token_edit.setPlaceholderText("hf_... (paste your Hugging Face Read token)")
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        existing = config.get_effective_token() or ""
        self.token_edit.setText(existing)
        self.token_edit.textChanged.connect(self._on_token_text_changed)
        input_row.addWidget(self.token_edit, 1)

        self.toggle_vis_btn = QPushButton("Show")
        self.toggle_vis_btn.setCheckable(True)
        self.toggle_vis_btn.toggled.connect(self._on_toggle_visibility)
        input_row.addWidget(self.toggle_vis_btn)

        self.verify_btn = QPushButton("Verify")
        self.verify_btn.setProperty("variant", "accent")
        self.verify_btn.clicked.connect(self._on_verify_clicked)
        input_row.addWidget(self.verify_btn)
        layout.addLayout(input_row)

        self.remember_chk = QCheckBox(
            f"Remember token on disk (plain text in {resolve_config_path().name})"
        )
        self.remember_chk.setChecked(config.remember_token)
        layout.addWidget(self.remember_chk)

        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        if config.is_using_system_token():
            colors = get_semantic_colors(config.theme_mode)
            self.status_lbl.setStyleSheet(f"color: {colors['muted']};")
            self.status_lbl.setText(
                "Using detected system Hugging Face CLI token (~/.cache/huggingface/token)."
            )
        layout.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        open_hf_btn = QPushButton("Get Token on huggingface.co ↗")
        open_hf_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://huggingface.co/settings/tokens"))
        )
        btn_row.addWidget(open_hf_btn)
        btn_row.addStretch(1)

        clear_btn = QPushButton("Clear Token")
        clear_btn.setProperty("variant", "danger")
        clear_btn.clicked.connect(self._on_clear)
        btn_row.addWidget(clear_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("Save")
        save_btn.setProperty("variant", "primary")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def done(self, result: int) -> None:
        self._closed = True
        super().done(result)

    def _on_token_text_changed(self) -> None:
        self.verified_status = None
        self.verified_token = None

    def _on_toggle_visibility(self, checked: bool) -> None:
        self.token_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.toggle_vis_btn.setText("Hide" if checked else "Show")

    def _on_verify_clicked(self) -> None:
        colors = get_semantic_colors(self._config.theme_mode)
        tok = self.token_edit.text().strip()
        if not tok:
            self.status_lbl.setStyleSheet(f"color: {colors['error']};")
            self.status_lbl.setText("Enter a token first to verify.")
            return
        self._verify_req_id += 1
        req_id = self._verify_req_id
        self.verify_btn.setEnabled(False)
        self.status_lbl.setStyleSheet(f"color: {colors['muted']};")
        self.status_lbl.setText("Verifying token with Hugging Face...")

        def task() -> TokenStatus:
            return self._hf_service.verify_token(tok)

        def on_ok(status: TokenStatus) -> None:
            if self._closed or req_id != self._verify_req_id:
                return
            c = get_semantic_colors(self._config.theme_mode)
            self.verify_btn.setEnabled(True)
            if self.token_edit.text().strip() == tok:
                self.verified_status = status
                self.verified_token = tok
            if status.authenticated:
                extra = f" ({status.fullname})" if status.fullname else ""
                self.status_lbl.setStyleSheet(f"color: {c['success']}; font-weight: 600;")
                self.status_lbl.setText(f"✓ Valid token — authenticated as @{status.username}{extra}")
            else:
                self.status_lbl.setStyleSheet(f"color: {c['error']};")
                self.status_lbl.setText(f"✕ {status.error or 'Invalid token'}")

        def on_err(msg: str) -> None:
            if self._closed or req_id != self._verify_req_id:
                return
            c = get_semantic_colors(self._config.theme_mode)
            self.verify_btn.setEnabled(True)
            self.status_lbl.setStyleSheet(f"color: {c['error']};")
            self.status_lbl.setText(f"✕ {msg}")

        self._run_async(task, on_ok, on_err)

    def _on_clear(self) -> None:
        self.token_edit.clear()
        self.remember_chk.setChecked(False)
        self._config.set_token("", False)
        self._config.save()
        self.verified_status = TokenStatus(authenticated=False)
        self.verified_token = ""
        self.accept()

    def _on_save(self) -> None:
        tok = self.token_edit.text().strip()
        self._config.set_token(tok, self.remember_chk.isChecked())
        self._config.save()
        self.accept()


class UpdateDialog(QDialog):
    """Dialog for checking GitHub Releases and installing verified .exe updates in-place."""

    progress_signal = Signal(int, int)

    def __init__(
        self,
        parent: QWidget,
        config: AppConfig,
        run_async: Callable[..., None],
        initial_info: UpdateInfo | None,
        on_restart_into_new_exe: Callable[[Path], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Check for Updates")
        self.setMinimumSize(540, 340)
        self._config = config
        self._run_async = run_async
        self._on_restart_into_new_exe = on_restart_into_new_exe
        self._closed = False
        self._installing = False
        self.latest_info: UpdateInfo | None = initial_info

        self.progress_signal.connect(self._on_progress_ui)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title = QLabel(f"{__app_name__} — Updates")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self.summary_lbl = QLabel(f"Installed version: v{__version__}")
        self.summary_lbl.setWordWrap(True)
        layout.addWidget(self.summary_lbl)

        self.notes_box = QPlainTextEdit()
        self.notes_box.setReadOnly(True)
        self.notes_box.setPlaceholderText("Release notes will appear here when a new version is found.")
        layout.addWidget(self.notes_box, 1)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 1000)
        self.pbar.setValue(0)
        self.pbar.setVisible(False)
        layout.addWidget(self.pbar)

        self.auto_chk = QCheckBox("Automatically check for updates on startup")
        self.auto_chk.setChecked(config.check_updates_on_startup)
        self.auto_chk.toggled.connect(self._on_auto_toggled)
        layout.addWidget(self.auto_chk)

        btn_row = QHBoxLayout()
        self.open_gh_btn = QPushButton("Open GitHub Releases ↗")
        self.open_gh_btn.clicked.connect(self._open_release_page)
        btn_row.addWidget(self.open_gh_btn)

        self.recheck_btn = QPushButton("Check Now")
        self.recheck_btn.clicked.connect(self._start_check)
        btn_row.addWidget(self.recheck_btn)

        btn_row.addStretch(1)

        is_mac = sys.platform == "darwin"
        install_label = "⬇ Download Verified DMG" if is_mac else "⬇ Install Update & Restart"
        self.install_btn = QPushButton(install_label)
        self.install_btn.setProperty("variant", "primary")
        self.install_btn.setVisible(False)
        self.install_btn.clicked.connect(self._start_self_update)
        btn_row.addWidget(self.install_btn)

        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

        if initial_info is not None and initial_info.update_available:
            self._render_info(initial_info)
        else:
            self._start_check()

    def done(self, result: int) -> None:
        if self._installing:
            return
        self._closed = True
        super().done(result)

    def _on_auto_toggled(self, checked: bool) -> None:
        self._config.check_updates_on_startup = checked
        self._config.save()

    def _open_release_page(self) -> None:
        url = self.latest_info.release_url if self.latest_info else RELEASES_PAGE_URL
        QDesktopServices.openUrl(QUrl(url))

    def _start_check(self) -> None:
        c = get_semantic_colors(self._config.theme_mode)
        self.recheck_btn.setEnabled(False)
        self.install_btn.setVisible(False)
        self.summary_lbl.setStyleSheet(f"color: {c['muted']};")
        self.summary_lbl.setText(f"Checking GitHub Releases (installed: v{__version__})...")

        def on_ok(info: UpdateInfo) -> None:
            if self._closed:
                return
            self.recheck_btn.setEnabled(True)
            self.latest_info = info
            self._render_info(info)

        def on_err(msg: str) -> None:
            if self._closed:
                return
            err_c = get_semantic_colors(self._config.theme_mode)
            self.recheck_btn.setEnabled(True)
            self.summary_lbl.setStyleSheet(f"color: {err_c['error']};")
            self.summary_lbl.setText(f"Could not check for updates: {msg}")

        self._run_async(lambda: check_for_updates(__version__), on_ok, on_err)

    def _render_info(self, info: UpdateInfo) -> None:
        c = get_semantic_colors(self._config.theme_mode)
        if info.no_releases_yet:
            self.summary_lbl.setStyleSheet(f"color: {c['success']}; font-weight: 600;")
            self.summary_lbl.setText(
                f"✓ You are running v{info.current_version} (no newer public release published yet)."
            )
            self.notes_box.setPlainText("No public releases found on GitHub yet.")
            self.install_btn.setVisible(False)
            return

        if info.update_available:
            pub = f" ({info.published_at})" if info.published_at else ""
            size_hint = f" • {format_bytes(info.exe_size)}" if info.exe_size > 0 else ""
            self.summary_lbl.setStyleSheet(f"color: {c['warning']}; font-weight: 700;")
            self.summary_lbl.setText(
                f"⬆ Update available: v{info.latest_version}{pub}{size_hint}  (installed: v{info.current_version})"
            )
            self.notes_box.setPlainText(info.release_notes or f"Release v{info.latest_version} is available.")
            is_mac = sys.platform == "darwin"
            can_auto_download = bool(info.exe_url and (is_mac or getattr(sys, "frozen", False)))
            self.install_btn.setVisible(can_auto_download)
            self.install_btn.setEnabled(can_auto_download)
            if not getattr(sys, "frozen", False) and not is_mac:
                self.notes_box.appendPlainText(
                    "\n[Running from Python source: pull latest changes with 'git pull', or download the release via 'Open GitHub Releases'.]"
                )
        else:
            self.summary_lbl.setStyleSheet(f"color: {c['success']}; font-weight: 600;")
            self.summary_lbl.setText(
                f"✓ You're up to date! Installed v{info.current_version} (latest release: v{info.latest_version})."
            )
            self.notes_box.setPlainText(info.release_notes or "No additional release notes.")
            self.install_btn.setVisible(False)

    def _on_progress_ui(self, downloaded: int, total: int) -> None:
        if total > 0:
            ratio = min(1.0, downloaded / total)
            self.pbar.setValue(int(ratio * 1000))
            self.pbar.setFormat(f"{ratio * 100:.1f}% ({format_bytes(downloaded)} / {format_bytes(total)})")
        else:
            self.pbar.setRange(0, 0)

    def _start_self_update(self) -> None:
        info = self.latest_info
        if info is None or not info.exe_url:
            return
        c = get_semantic_colors(self._config.theme_mode)
        self._installing = True
        self.install_btn.setEnabled(False)
        self.recheck_btn.setEnabled(False)
        self.close_btn.setEnabled(False)
        self.pbar.setRange(0, 1000)
        self.pbar.setValue(0)
        self.pbar.setVisible(True)
        self.summary_lbl.setStyleSheet(f"color: {c['info']}; font-weight: 600;")
        self.summary_lbl.setText(
            f"Downloading & verifying SHA-256 checksum for v{info.latest_version}..."
        )

        is_mac = sys.platform == "darwin"

        def task() -> Path:
            cb = lambda done, tot: self.progress_signal.emit(done, tot)
            if is_mac:
                return download_verified_mac_update(info, progress_cb=cb)
            return apply_self_update(info, progress_cb=cb)

        def on_ok(updated_path: Path) -> None:
            self._installing = False
            if is_mac:
                c_ok = get_semantic_colors(self._config.theme_mode)
                self.close_btn.setEnabled(True)
                self.pbar.setValue(1000)
                self.summary_lbl.setStyleSheet(f"color: {c_ok['success']}; font-weight: 700;")
                self.summary_lbl.setText(
                    f"✓ Verified DMG saved to {updated_path}. Opening disk image..."
                )
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(updated_path)))
                return
            self.accept()
            self._on_restart_into_new_exe(updated_path)

        def on_err(msg: str) -> None:
            err_c = get_semantic_colors(self._config.theme_mode)
            self._installing = False
            self.install_btn.setEnabled(True)
            self.recheck_btn.setEnabled(True)
            self.close_btn.setEnabled(True)
            self.pbar.setVisible(False)
            self.summary_lbl.setStyleSheet(f"color: {err_c['error']}; font-weight: 600;")
            self.summary_lbl.setText(f"Update failed: {msg}")

        self._run_async(task, on_ok, on_err)


class MainWindow(QMainWindow):
    """Primary desktop window for HF Hub Downloader."""

    job_updated_signal = Signal(str)

    MODEL_TAG_PRESETS = [
        ("All Tags", ""),
        ("GGUF", "gguf"),
        ("Safetensors", "safetensors"),
        ("Transformers", "transformers"),
        ("Text Generation", "text-generation"),
        ("Image-Text-to-Text", "image-text-to-text"),
        ("Text-to-Image", "text-to-image"),
        ("Speech (ASR)", "automatic-speech-recognition"),
        ("Sentence Similarity", "sentence-similarity"),
    ]

    DATASET_TAG_PRESETS = [
        ("All Tags", ""),
        ("Parquet", "parquet"),
        ("JSON", "json"),
        ("CSV", "csv"),
        ("Arrow", "arrow"),
        ("Text", "text"),
        ("Image", "image"),
        ("Audio", "audio"),
    ]

    def __init__(self, config: AppConfig | None = None, auto_initial_search: bool = True) -> None:
        super().__init__()
        self.config = config or AppConfig.load()
        self.hf_service = HuggingFaceService()
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(6)
        self._active_workers: set[AsyncCall] = set()

        self.current_repo_type: str = "model"
        self.current_repo: RepoDetails | None = None
        self._updating_checks: bool = False
        self._updating_branch_combo: bool = False
        self._active_ext_filter: str = ""
        self._search_req_id: int = 0
        self._repo_req_id: int = 0
        self._cached_update_info: UpdateInfo | None = None

        cleanup_old_executable()

        self._dest_debounce_timer = QTimer(self)
        self._dest_debounce_timer.setSingleShot(True)
        self._dest_debounce_timer.setInterval(400)
        self._dest_debounce_timer.timeout.connect(self._on_dest_settings_changed)

        # Track queue UI tree items by job_id
        self._job_tree_items: dict[str, QTreeWidgetItem] = {}
        self._job_progress_bars: dict[str, QProgressBar] = {}
        self._job_pause_buttons: dict[str, QPushButton] = {}
        self._job_cancel_buttons: dict[str, QPushButton] = {}
        self._file_tree_items: dict[tuple[str, str], QTreeWidgetItem] = {}
        self._file_progress_bars: dict[tuple[str, str], QProgressBar] = {}

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.setWindowIcon(create_app_icon())
        self.resize(1260, 840)
        self.setMinimumSize(960, 660)

        self.job_updated_signal.connect(self._on_job_updated_ui)
        self.download_manager = DownloadManager(
            on_job_updated=lambda job: self.job_updated_signal.emit(job.job_id),
            token_provider=self.config.get_effective_token,
        )

        self._build_ui()
        self._populate_recent_repos()
        self._refresh_destination_preview()
        self._verify_initial_token()

        if auto_initial_search:
            QTimer.singleShot(100, self._trigger_search)
            if self.config.check_updates_on_startup:
                QTimer.singleShot(1200, self._check_updates_silently)

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header_bar())

        body_wrap = QWidget()
        body_layout = QVBoxLayout(body_wrap)
        body_layout.setContentsMargins(10, 10, 10, 10)
        body_layout.setSpacing(8)

        self.main_v_splitter = QSplitter(Qt.Orientation.Vertical)
        self.top_h_splitter = QSplitter(Qt.Orientation.Horizontal)

        self.top_h_splitter.addWidget(self._build_search_pane())
        self.top_h_splitter.addWidget(self._build_inspector_pane())
        self.top_h_splitter.setStretchFactor(0, 4)
        self.top_h_splitter.setStretchFactor(1, 7)
        self.top_h_splitter.setSizes([430, 810])

        self.main_v_splitter.addWidget(self.top_h_splitter)
        self.main_v_splitter.addWidget(self._build_queue_pane())
        self.main_v_splitter.setStretchFactor(0, 7)
        self.main_v_splitter.setStretchFactor(1, 3)
        self.main_v_splitter.setSizes([540, 240])

        body_layout.addWidget(self.main_v_splitter, 1)
        root_layout.addWidget(body_wrap, 1)
        self.setCentralWidget(central)

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        status_bar.showMessage("Ready — search Hugging Face or paste any repository ID / URL above.")

    def _build_header_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("HeaderBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        # Brand block
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        title_lbl = QLabel("Hugging Face GUI")
        title_lbl.setObjectName("AppTitle")
        sub_lbl = QLabel("Models & Datasets Downloader")
        sub_lbl.setObjectName("AppSubtitle")
        brand_col.addWidget(title_lbl)
        brand_col.addWidget(sub_lbl)
        layout.addLayout(brand_col)

        layout.addSpacing(8)

        # Model / Dataset Segmented Toggle
        seg_group = QButtonGroup(self)
        seg_group.setExclusive(True)
        self.models_seg_btn = QPushButton("Models")
        self.models_seg_btn.setProperty("variant", "seg")
        self.models_seg_btn.setCheckable(True)
        self.models_seg_btn.setChecked(True)

        self.datasets_seg_btn = QPushButton("Datasets")
        self.datasets_seg_btn.setProperty("variant", "seg")
        self.datasets_seg_btn.setCheckable(True)

        seg_group.addButton(self.models_seg_btn)
        seg_group.addButton(self.datasets_seg_btn)
        self.models_seg_btn.clicked.connect(lambda: self._switch_repo_type("model"))
        self.datasets_seg_btn.clicked.connect(lambda: self._switch_repo_type("dataset"))

        seg_box = QHBoxLayout()
        seg_box.setSpacing(4)
        seg_box.addWidget(self.models_seg_btn)
        seg_box.addWidget(self.datasets_seg_btn)
        layout.addLayout(seg_box)

        # Direct Repo / URL Combo Input
        self.repo_input = QComboBox()
        self.repo_input.setEditable(True)
        self.repo_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        line_edit = self.repo_input.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText(
                "Paste owner/repo, Hugging Face URL, or CLI command (e.g. bartowski/Llama-3.2-1B-Instruct-GGUF)..."
            )
            line_edit.setClearButtonEnabled(True)
            line_edit.returnPressed.connect(self._on_load_repo_clicked)
        layout.addWidget(self.repo_input, 1)

        # Revision / Branch selector
        rev_lbl = QLabel("Branch:")
        rev_lbl.setObjectName("MutedLabel")
        layout.addWidget(rev_lbl)

        self.branch_combo = QComboBox()
        self.branch_combo.setEditable(True)
        self.branch_combo.setMinimumWidth(110)
        self.branch_combo.addItem("main")
        self.branch_combo.activated.connect(self._on_branch_activated)
        layout.addWidget(self.branch_combo)

        self.load_repo_btn = QPushButton("Fetch Files")
        self.load_repo_btn.setProperty("variant", "primary")
        self.load_repo_btn.clicked.connect(self._on_load_repo_clicked)
        layout.addWidget(self.load_repo_btn)

        # Token button
        self.token_btn = QPushButton("🔑 HF Token")
        self.token_btn.setToolTip("Configure Hugging Face token for gated or private models")
        self.token_btn.clicked.connect(self._open_token_dialog)
        layout.addWidget(self.token_btn)

        # Update check button
        self.update_btn = QPushButton("↻ Updates")
        self.update_btn.setToolTip(f"Check GitHub Releases for updates (installed: v{__version__})")
        self.update_btn.clicked.connect(self._open_update_dialog)
        layout.addWidget(self.update_btn)

        # Light / Dark theme toggle button
        self.theme_btn = QPushButton()
        self.theme_btn.clicked.connect(self._toggle_theme)
        self._sync_theme_button_label()
        layout.addWidget(self.theme_btn)

        return bar

    def _build_search_pane(self) -> QFrame:
        card = QFrame()
        card.setObjectName("CardPanel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QHBoxLayout()
        self.search_title_lbl = QLabel("Explore Models")
        self.search_title_lbl.setObjectName("SectionTitle")
        hdr.addWidget(self.search_title_lbl)
        hdr.addStretch(1)
        self.search_count_lbl = QLabel("")
        self.search_count_lbl.setObjectName("MutedLabel")
        hdr.addWidget(self.search_count_lbl)
        layout.addLayout(hdr)

        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search Hugging Face (e.g. qwen gguf, whisper)...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.returnPressed.connect(self._trigger_search)
        search_row.addWidget(self.search_edit, 1)

        self.search_btn = QPushButton("Search")
        self.search_btn.setProperty("variant", "accent")
        self.search_btn.clicked.connect(self._trigger_search)
        search_row.addWidget(self.search_btn)
        layout.addLayout(search_row)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("🔥 Trending", "trending_score")
        self.sort_combo.addItem("⬇ Most Downloads", "downloads")
        self.sort_combo.addItem("♥ Most Likes", "likes")
        self.sort_combo.addItem("🕒 Recently Updated", "last_modified")
        self.sort_combo.currentIndexChanged.connect(self._trigger_search)
        filter_row.addWidget(self.sort_combo, 1)

        self.tag_combo = QComboBox()
        self._populate_tag_presets("model")
        self.tag_combo.currentIndexChanged.connect(self._trigger_search)
        filter_row.addWidget(self.tag_combo, 1)
        layout.addLayout(filter_row)

        self.search_tree = QTreeWidget()
        self.search_tree.setColumnCount(3)
        self.search_tree.setHeaderLabels(["Repository", "Downloads", "Likes"])
        self.search_tree.setRootIsDecorated(False)
        self.search_tree.setAlternatingRowColors(True)
        self.search_tree.setSortingEnabled(True)
        search_hdr = self.search_tree.header()
        search_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        search_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        search_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.search_tree.itemClicked.connect(self._on_search_item_clicked)
        self.search_tree.itemActivated.connect(self._on_search_item_clicked)
        self.search_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.search_tree.customContextMenuRequested.connect(self._on_search_context_menu)
        layout.addWidget(self.search_tree, 1)

        hint = QLabel("Tip: Click any result to inspect & select its files.")
        hint.setObjectName("MutedLabel")
        layout.addWidget(hint)
        return card

    def _build_inspector_pane(self) -> QFrame:
        card = QFrame()
        card.setObjectName("CardPanel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Repo Summary Header
        info_row = QHBoxLayout()
        info_row.setSpacing(8)

        self.repo_type_badge = QLabel("MODEL")
        self.repo_type_badge.setObjectName("TypeBadge")
        self.repo_type_badge.setVisible(False)
        info_row.addWidget(self.repo_type_badge)

        self.repo_title_lbl = QLabel("No repository loaded")
        self.repo_title_lbl.setObjectName("RepoTitle")
        self.repo_title_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_row.addWidget(self.repo_title_lbl)

        self.gated_badge = QLabel("🔒 Gated Repo")
        self.gated_badge.setObjectName("WarningBadge")
        self.gated_badge.setToolTip(
            "This repo requires accepting access terms on huggingface.co and adding your HF Token."
        )
        self.gated_badge.setVisible(False)
        info_row.addWidget(self.gated_badge)

        info_row.addStretch(1)

        self.repo_stats_lbl = QLabel("Select a repository from search or paste an ID/URL above.")
        self.repo_stats_lbl.setObjectName("MutedLabel")
        info_row.addWidget(self.repo_stats_lbl)

        self.open_hf_page_btn = QPushButton("Open on HF ↗")
        self.open_hf_page_btn.setEnabled(False)
        self.open_hf_page_btn.clicked.connect(self._open_current_repo_in_browser)
        info_row.addWidget(self.open_hf_page_btn)
        layout.addLayout(info_row)

        # File Filter & Selection Toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.file_filter_edit = QLineEdit()
        self.file_filter_edit.setPlaceholderText(
            "Filter files by name, quantization, or glob (e.g. Q4_K_M, *.gguf, *.safetensors, data/*)..."
        )
        self.file_filter_edit.setClearButtonEnabled(True)
        self.file_filter_edit.textChanged.connect(self._apply_file_filter)
        toolbar.addWidget(self.file_filter_edit, 1)

        self.sel_visible_btn = QPushButton("Select Visible")
        self.sel_visible_btn.clicked.connect(self._select_visible_files)
        toolbar.addWidget(self.sel_visible_btn)

        self.sel_all_btn = QPushButton("Select All")
        self.sel_all_btn.clicked.connect(self._select_all_files)
        toolbar.addWidget(self.sel_all_btn)

        self.sel_none_btn = QPushButton("Clear")
        self.sel_none_btn.clicked.connect(self._clear_file_selection)
        toolbar.addWidget(self.sel_none_btn)
        layout.addLayout(toolbar)

        # Dynamic Extension Quick-Filter Chips Row
        self.chips_container = QWidget()
        self.chips_layout = QHBoxLayout(self.chips_container)
        self.chips_layout.setContentsMargins(0, 0, 0, 0)
        self.chips_layout.setSpacing(5)
        self.chips_container.setVisible(False)
        layout.addWidget(self.chips_container)

        # File Picker Tree
        self.files_tree = QTreeWidget()
        self.files_tree.setColumnCount(4)
        self.files_tree.setHeaderLabels(["File", "Folder", "Type", "Size"])
        self.files_tree.setRootIsDecorated(False)
        self.files_tree.setAlternatingRowColors(True)
        self.files_tree.setSortingEnabled(True)
        self.files_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        f_hdr = self.files_tree.header()
        f_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        f_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        f_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        f_hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.files_tree.itemChanged.connect(self._on_file_item_changed)
        self.files_tree.itemClicked.connect(self._on_file_row_clicked)
        self.files_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.files_tree.customContextMenuRequested.connect(self._on_files_context_menu)
        layout.addWidget(self.files_tree, 1)

        # Destination & Storage Settings Sub-card
        dest_card = QFrame()
        dest_card.setObjectName("SubtleCard")
        dest_layout = QVBoxLayout(dest_card)
        dest_layout.setContentsMargins(10, 8, 10, 8)
        dest_layout.setSpacing(6)

        # Row 1: Location picker + Mode
        loc_row = QHBoxLayout()
        loc_row.setSpacing(6)

        loc_lbl = QLabel("Save Location:")
        loc_lbl.setStyleSheet("font-weight: 600;")
        loc_row.addWidget(loc_lbl)

        self.dest_dir_edit = QLineEdit(self.config.download_dir)
        self.dest_dir_edit.setPlaceholderText("Choose download folder...")
        self.dest_dir_edit.textChanged.connect(self._on_dest_text_changed)
        self.dest_dir_edit.editingFinished.connect(self._on_dest_settings_changed)
        loc_row.addWidget(self.dest_dir_edit, 1)

        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_destination)
        loc_row.addWidget(browse_btn)

        open_dest_btn = QPushButton("Open Folder")
        open_dest_btn.clicked.connect(self._open_destination_folder)
        loc_row.addWidget(open_dest_btn)

        mode_lbl = QLabel("Format:")
        mode_lbl.setObjectName("MutedLabel")
        loc_row.addWidget(mode_lbl)

        self.save_mode_combo = QComboBox()
        self.save_mode_combo.addItem("Clean Local Folder (No symlinks)", "local_dir")
        self.save_mode_combo.addItem("Hugging Face Hub Cache", "hf_cache")
        if self.config.save_mode == "hf_cache":
            self.save_mode_combo.setCurrentIndex(1)
        self.save_mode_combo.currentIndexChanged.connect(self._on_dest_settings_changed)
        loc_row.addWidget(self.save_mode_combo)
        dest_layout.addLayout(loc_row)

        # Row 2: Options checkboxes
        opts_row = QHBoxLayout()
        opts_row.setSpacing(12)

        self.subfolder_chk = QCheckBox("Repo subfolder")
        self.subfolder_chk.setChecked(self.config.create_repo_subfolder)
        self.subfolder_chk.setToolTip("Saves files inside <Save Location>/<Repo Name>/ to keep models organized")
        self.subfolder_chk.toggled.connect(self._on_dest_settings_changed)
        opts_row.addWidget(self.subfolder_chk)

        self.owner_prefix_chk = QCheckBox("Include author")
        self.owner_prefix_chk.setChecked(self.config.include_owner_in_subfolder)
        self.owner_prefix_chk.setToolTip("Names the subfolder <owner>--<repo> instead of <repo>")
        self.owner_prefix_chk.toggled.connect(self._on_dest_settings_changed)
        opts_row.addWidget(self.owner_prefix_chk)

        self.clean_cache_chk = QCheckBox("Clean .cache when done")
        self.clean_cache_chk.setChecked(self.config.clean_local_cache_on_complete)
        self.clean_cache_chk.setToolTip(
            "Deletes the temporary <target>/.cache download tracking folder once all files finish"
        )
        self.clean_cache_chk.toggled.connect(self._on_dest_settings_changed)
        opts_row.addWidget(self.clean_cache_chk)

        self.force_dl_chk = QCheckBox("Force re-download")
        self.force_dl_chk.setChecked(False)
        self.force_dl_chk.setToolTip("Overwrite existing files even if already downloaded")
        opts_row.addWidget(self.force_dl_chk)

        self.xet_chk = QCheckBox("Xet (experimental)")
        self.xet_chk.setChecked(self.config.enable_xet)
        self.xet_chk.setToolTip(
            "Leave unchecked for reliable resumable HTTPS downloads (recommended on Windows). "
            "Enable only if you want experimental hf_xet CAS transfers."
        )
        self.xet_chk.toggled.connect(self._on_dest_settings_changed)
        opts_row.addWidget(self.xet_chk)

        opts_row.addStretch(1)
        dest_layout.addLayout(opts_row)

        # Row 3: Selection Summary, Resolved Target Preview, Free Disk Space & Download CTA
        cta_row = QHBoxLayout()
        cta_row.setSpacing(10)

        summary_col = QVBoxLayout()
        summary_col.setSpacing(2)
        self.selection_summary_lbl = QLabel("Selected: 0 files (0 B)")
        self.selection_summary_lbl.setObjectName("SelectionSummary")
        summary_col.addWidget(self.selection_summary_lbl)

        self.resolved_path_lbl = QLabel("")
        self.resolved_path_lbl.setObjectName("DiskOkLabel")
        summary_col.addWidget(self.resolved_path_lbl)
        cta_row.addLayout(summary_col, 1)

        self.download_btn = QPushButton("⬇  Download Selected")
        self.download_btn.setProperty("variant", "primary")
        self.download_btn.setMinimumHeight(36)
        self.download_btn.setMinimumWidth(190)
        self.download_btn.setEnabled(False)
        self.download_btn.clicked.connect(self._on_download_selected_clicked)
        cta_row.addWidget(self.download_btn)

        dest_layout.addLayout(cta_row)
        layout.addWidget(dest_card)
        return card

    def _build_queue_pane(self) -> QFrame:
        card = QFrame()
        card.setObjectName("CardPanel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self.queue_title_lbl = QLabel("Download Queue (0)")
        self.queue_title_lbl.setObjectName("SectionTitle")
        hdr.addWidget(self.queue_title_lbl)

        hint_lbl = QLabel("Expand any job (▸) to view per-file progress bars")
        hint_lbl.setObjectName("MutedLabel")
        hdr.addWidget(hint_lbl)
        hdr.addStretch(1)

        self.q_pause_btn = QPushButton("⏸ Pause Selected")
        self.q_pause_btn.clicked.connect(self._pause_selected_job)
        hdr.addWidget(self.q_pause_btn)

        self.q_resume_btn = QPushButton("▶ Resume Selected")
        self.q_resume_btn.clicked.connect(self._resume_selected_job)
        hdr.addWidget(self.q_resume_btn)

        self.q_cancel_btn = QPushButton("✕ Cancel Selected")
        self.q_cancel_btn.setProperty("variant", "danger")
        self.q_cancel_btn.clicked.connect(self._cancel_selected_job)
        hdr.addWidget(self.q_cancel_btn)

        self.q_clear_btn = QPushButton("Clear Finished")
        self.q_clear_btn.clicked.connect(self._clear_finished_jobs)
        hdr.addWidget(self.q_clear_btn)
        layout.addLayout(hdr)

        self.queue_tree = QTreeWidget()
        self.queue_tree.setObjectName("QueueTree")
        self.queue_tree.setColumnCount(7)
        self.queue_tree.setHeaderLabels(
            ["Repository / File", "Status", "Progress", "Speed", "ETA", "Destination", "Actions"]
        )
        self.queue_tree.setAlternatingRowColors(True)
        q_hdr = self.queue_tree.header()
        q_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.queue_tree.setColumnWidth(0, 270)
        q_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        q_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.queue_tree.setColumnWidth(2, 240)
        q_hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        q_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        q_hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        q_hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.queue_tree.setColumnWidth(6, 210)
        self.queue_tree.itemExpanded.connect(self._on_queue_item_expanded)
        self.queue_tree.itemDoubleClicked.connect(self._on_queue_item_double_clicked)
        self.queue_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.queue_tree.customContextMenuRequested.connect(self._on_queue_context_menu)
        layout.addWidget(self.queue_tree, 1)

        return card

    # ------------------------------------------------------------------
    # Async Worker Helper
    # ------------------------------------------------------------------
    def _run_async(
        self,
        fn: Callable[[], Any],
        on_success: Callable[[Any], None],
        on_error: Callable[[str], None],
        *,
        repo_id: str | None = None,
    ) -> None:
        worker = AsyncCall(fn, repo_id=repo_id)
        self._active_workers.add(worker)

        def cleanup() -> None:
            self._active_workers.discard(worker)

        worker.signals.succeeded.connect(on_success)
        worker.signals.failed.connect(on_error)
        worker.signals.finished.connect(cleanup)
        self._thread_pool.start(worker)

    # ------------------------------------------------------------------
    # Token & Auth Management
    # ------------------------------------------------------------------
    def _verify_initial_token(self) -> None:
        tok = self.config.get_effective_token()
        if not tok:
            self._update_token_button_ui(None)
            return
        self.token_btn.setText("🔑 Checking...")
        self._run_async(
            lambda: self.hf_service.verify_token(tok),
            self._update_token_button_ui,
            lambda _err: self._update_token_button_ui(TokenStatus(authenticated=False)),
        )

    def _update_token_button_ui(self, status: TokenStatus | None) -> None:
        if status and status.authenticated and status.username:
            self.token_btn.setText(f"🔑 @{status.username}")
            self.token_btn.setProperty("variant", "token_ok")
            self.token_btn.setToolTip(f"Authenticated with Hugging Face as @{status.username}")
        elif self.config.get_effective_token():
            self.token_btn.setText("🔑 Token Invalid")
            self.token_btn.setProperty("variant", "danger")
            self.token_btn.setToolTip(status.error if status and status.error else "Token verification failed")
        else:
            self.token_btn.setText("🔑 HF Token")
            self.token_btn.setProperty("variant", "")
            self.token_btn.setToolTip("Optional: Add an HF Read token for gated or private repos")
        self.token_btn.style().unpolish(self.token_btn)
        self.token_btn.style().polish(self.token_btn)

    def _open_token_dialog(self) -> None:
        dlg = TokenDialog(self, self.config, self.hf_service, self._run_async)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            current_tok = self.config.get_effective_token() or ""
            if (
                dlg.verified_status is not None
                and dlg.verified_token == current_tok
                and (dlg.verified_status.authenticated or not current_tok)
            ):
                self._update_token_button_ui(dlg.verified_status)
            else:
                self._verify_initial_token()

    def _check_updates_silently(self) -> None:
        def on_ok(info: UpdateInfo) -> None:
            self._cached_update_info = info
            if info.update_available:
                self.update_btn.setText(f"⬆ Update v{info.latest_version}")
                self.update_btn.setProperty("variant", "update_ready")
                self.update_btn.setToolTip(
                    f"New version v{info.latest_version} is available! Click to view & install."
                )
                self.update_btn.style().unpolish(self.update_btn)
                self.update_btn.style().polish(self.update_btn)
                self.statusBar().showMessage(
                    f"Update available: v{info.latest_version} — click '⬆ Update v{info.latest_version}' in the top right.",
                    10000,
                )

        self._run_async(lambda: check_for_updates(__version__), on_ok, lambda _err: None)

    def _open_update_dialog(self) -> None:
        dlg = UpdateDialog(
            self,
            self.config,
            self._run_async,
            self._cached_update_info,
            self._restart_into_updated_exe,
        )
        dlg.exec()
        if dlg.latest_info is not None:
            self._cached_update_info = dlg.latest_info

    def _restart_into_updated_exe(self, updated_exe: Path) -> None:
        self._dest_debounce_timer.stop()
        try:
            self.config.save()
        except OSError:
            pass
        self.download_manager.shutdown()
        try:
            subprocess.Popen([str(updated_exe)], close_fds=True)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Update Installed",
                f"The new executable was installed at:\n{updated_exe}\n\n"
                f"Could not auto-relaunch ({exc}). Please launch it manually.",
            )
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _sync_theme_button_label(self) -> None:
        is_light = normalize_theme_mode(self.config.theme_mode) == "light"
        if is_light:
            self.theme_btn.setText("🌙 Dark")
            self.theme_btn.setToolTip("Switch to Dark Mode")
        else:
            self.theme_btn.setText("☀ Light")
            self.theme_btn.setToolTip("Switch to Light Mode")

    def _toggle_theme(self) -> None:
        current = normalize_theme_mode(self.config.theme_mode)
        new_mode = "light" if current == "dark" else "dark"
        self.config.theme_mode = new_mode
        self.config.save()

        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, new_mode)

        self._sync_theme_button_label()
        # Refresh dynamic foreground colors on any existing queue rows
        for job in self.download_manager.jobs:
            self._on_job_updated_ui(job.job_id)

    # ------------------------------------------------------------------
    # Repo Type Switching & Live Search
    # ------------------------------------------------------------------
    def _populate_tag_presets(self, repo_type: str) -> None:
        self.tag_combo.blockSignals(True)
        self.tag_combo.clear()
        presets = self.DATASET_TAG_PRESETS if repo_type == "dataset" else self.MODEL_TAG_PRESETS
        for label, val in presets:
            self.tag_combo.addItem(label, val)
        self.tag_combo.blockSignals(False)

    def _switch_repo_type(self, repo_type: str, trigger_search: bool = True) -> None:
        normalized = "dataset" if repo_type == "dataset" else "model"
        changed = normalized != self.current_repo_type
        self.current_repo_type = normalized
        self.models_seg_btn.setChecked(normalized == "model")
        self.datasets_seg_btn.setChecked(normalized == "dataset")
        self.search_title_lbl.setText("Explore Datasets" if normalized == "dataset" else "Explore Models")
        self.search_edit.setPlaceholderText(
            "Search datasets (e.g. fineweb, alpaca, gsm8k)..."
            if normalized == "dataset"
            else "Search models (e.g. llama 3 gguf, qwen 2.5, flux)..."
        )
        if changed:
            self._populate_tag_presets(normalized)
            if trigger_search:
                self._trigger_search()

    def _trigger_search(self) -> None:
        self._search_req_id += 1
        req_id = self._search_req_id
        query = self.search_edit.text().strip()
        repo_type = self.current_repo_type
        sort_key = str(self.sort_combo.currentData() or "trending_score")
        tag_filter = str(self.tag_combo.currentData() or "") or None
        token = self.config.get_effective_token()

        self.search_btn.setEnabled(False)
        self.search_count_lbl.setText("Searching...")

        def task() -> list[RepoSearchResult]:
            return self.hf_service.search_repos(
                query=query,
                repo_type=repo_type,
                sort=sort_key,
                filter_tag=tag_filter,
                limit=45,
                token=token,
            )

        def on_ok(results: list[RepoSearchResult]) -> None:
            if req_id != self._search_req_id:
                return
            self.search_btn.setEnabled(True)
            self._populate_search_results(results)

        def on_err(msg: str) -> None:
            if req_id != self._search_req_id:
                return
            self.search_btn.setEnabled(True)
            self.search_count_lbl.setText("Error")
            self.statusBar().showMessage(f"Search error: {msg}", 8000)

        self._run_async(task, on_ok, on_err)

    def _populate_search_results(self, results: list[RepoSearchResult]) -> None:
        self.search_tree.setSortingEnabled(False)
        self.search_tree.clear()
        for item_data in results:
            prefix = "🔒 " if item_data.gated else ""
            row = SortableTreeItem(
                [
                    f"{prefix}{item_data.repo_id}",
                    format_count(item_data.downloads),
                    format_count(item_data.likes),
                ]
            )
            row.setData(0, PAYLOAD_ROLE, item_data)
            row.setData(1, SORT_NUMERIC_ROLE, item_data.downloads)
            row.setData(2, SORT_NUMERIC_ROLE, item_data.likes)
            row.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            tip_parts = [f"Repo: {item_data.repo_id} ({item_data.repo_type})"]
            if item_data.pipeline_tag:
                tip_parts.append(f"Task: {item_data.pipeline_tag}")
            if item_data.last_modified:
                tip_parts.append(f"Updated: {item_data.last_modified}")
            if item_data.gated:
                tip_parts.append("Status: Gated (requires HF Token & license acceptance)")
            tip = "\n".join(tip_parts)
            for col in range(3):
                row.setToolTip(col, tip)

            self.search_tree.addTopLevelItem(row)

        self.search_tree.setSortingEnabled(True)
        self.search_count_lbl.setText(f"{len(results)} results")

    def _on_search_item_clicked(self, item: QTreeWidgetItem) -> None:
        payload: RepoSearchResult | None = item.data(0, PAYLOAD_ROLE)
        if payload is None:
            return
        self.repo_input.setCurrentText(payload.repo_id)
        self._load_repository(
            ParsedRepoInput(repo_id=payload.repo_id, repo_type=payload.repo_type)
        )

    # ------------------------------------------------------------------
    # Repository Loading & File Picker
    # ------------------------------------------------------------------
    def _populate_recent_repos(self) -> None:
        current_text = self.repo_input.currentText()
        self.repo_input.blockSignals(True)
        self.repo_input.clear()
        for entry in self.config.recent_repos:
            rid = entry.get("repo_id", "")
            rtype = entry.get("repo_type", "model")
            if rid:
                display = f"datasets/{rid}" if rtype == "dataset" else rid
                self.repo_input.addItem(display)
        self.repo_input.setCurrentText(current_text)
        self.repo_input.blockSignals(False)

    def _on_load_repo_clicked(self) -> None:
        raw = self.repo_input.currentText().strip()
        try:
            parsed = parse_hf_input(raw, default_repo_type=self.current_repo_type)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Repository Input", str(exc))
            return

        # If user chose a non-default branch manually and didn't specify one in the URL, preserve it
        branch_text = self.branch_combo.currentText().strip()
        if (
            parsed.revision is None
            and self.current_repo is not None
            and self.current_repo.repo_id == parsed.repo_id
            and branch_text
        ):
            parsed = ParsedRepoInput(
                repo_id=parsed.repo_id,
                repo_type=parsed.repo_type,
                revision=branch_text,
                preselected_file=parsed.preselected_file,
                include_pattern=parsed.include_pattern,
            )

        self._load_repository(parsed)

    def _on_branch_activated(self) -> None:
        if self._updating_branch_combo or self.current_repo is None:
            return
        rev = self.branch_combo.currentText().strip() or "main"
        if rev == self.current_repo.revision:
            return
        self._load_repository(
            ParsedRepoInput(
                repo_id=self.current_repo.repo_id,
                repo_type=self.current_repo.repo_type,
                revision=rev,
            )
        )

    def _load_repository(self, parsed: ParsedRepoInput) -> None:
        self._repo_req_id += 1
        req_id = self._repo_req_id
        token = self.config.get_effective_token()

        self.load_repo_btn.setEnabled(False)
        self.load_repo_btn.setText("Loading...")
        self.statusBar().showMessage(f"Fetching file manifest for {parsed.repo_id}...")

        def task() -> RepoDetails:
            return self.hf_service.fetch_repo_details(
                repo_id=parsed.repo_id,
                repo_type=parsed.repo_type,
                revision=parsed.revision,
                token=token,
                allow_type_fallback=True,
            )

        def on_ok(details: RepoDetails) -> None:
            if req_id != self._repo_req_id:
                return
            self.load_repo_btn.setEnabled(True)
            self.load_repo_btn.setText("Fetch Files")
            self._apply_loaded_repo(details, parsed)

        def on_err(msg: str) -> None:
            if req_id != self._repo_req_id:
                return
            self.load_repo_btn.setEnabled(True)
            self.load_repo_btn.setText("Fetch Files")
            self.statusBar().showMessage(f"Failed to load {parsed.repo_id}", 8000)
            QMessageBox.warning(self, "Could Not Load Repository", msg)

        self._run_async(task, on_ok, on_err, repo_id=parsed.repo_id)

    def _apply_loaded_repo(self, details: RepoDetails, parsed: ParsedRepoInput) -> None:
        self.current_repo = details
        if details.repo_type != self.current_repo_type:
            self._switch_repo_type(details.repo_type, trigger_search=False)

        self.config.add_recent_repo(details.repo_id, details.repo_type)
        self.config.save()
        self._populate_recent_repos()
        self.repo_input.setCurrentText(details.repo_id)

        # Update branch combo
        self._updating_branch_combo = True
        self.branch_combo.clear()
        all_refs = list(details.branches) + [t for t in details.tags if t not in details.branches]
        if details.revision not in all_refs:
            all_refs.insert(0, details.revision)
        for ref in all_refs:
            self.branch_combo.addItem(ref)
        self.branch_combo.setCurrentText(details.revision)
        self._updating_branch_combo = False

        # Update header badges
        self.repo_type_badge.setText(details.repo_type.upper())
        self.repo_type_badge.setVisible(True)
        self.repo_title_lbl.setText(details.repo_id)
        self.gated_badge.setVisible(bool(details.gated))
        self.open_hf_page_btn.setEnabled(True)
        self.repo_stats_lbl.setText(
            f"{len(details.files)} files • Total {format_bytes(details.total_size)} • "
            f"⬇ {format_count(details.downloads)} • ♥ {format_count(details.likes)}"
        )

        # Build dynamic extension filter chips
        self._active_ext_filter = ""
        self._rebuild_extension_chips(details.files)

        # Decide smart initial check state:
        # 1. Direct file URL -> preselect only that file
        # 2. Include pattern -> preselect matching files
        # 3. Multi-GGUF collection (>= 2 .gguf files) -> start unchecked so user picks their quantization
        # 4. Standard model / dataset -> preselect all files for 1-click download
        gguf_count = sum(1 for f in details.files if f.extension == ".gguf")
        is_multi_gguf = gguf_count >= 2

        self._updating_checks = True
        self.files_tree.setSortingEnabled(False)
        self.files_tree.clear()

        preselect_target_item: QTreeWidgetItem | None = None
        for f in details.files:
            type_label = f"{f.extension} (LFS)" if f.is_lfs and f.extension != "(no ext)" else (
                "LFS" if f.is_lfs else f.extension
            )
            item = SortableTreeItem(
                [
                    f.filename if not f.folder else f.rfilename,
                    f.folder or "/",
                    type_label,
                    format_bytes(f.size),
                ]
            )
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsEnabled
            )
            item.setData(0, PAYLOAD_ROLE, f)
            item.setData(3, SORT_NUMERIC_ROLE, f.size)
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setToolTip(0, f"{f.rfilename} ({format_bytes(f.size)})")

            should_check = False
            if parsed.preselected_file:
                should_check = f.rfilename == parsed.preselected_file or f.filename == parsed.preselected_file
            elif parsed.include_pattern:
                pat = parsed.include_pattern
                should_check = (
                    fnmatch.fnmatch(f.rfilename.lower(), pat.lower())
                    or fnmatch.fnmatch(f.filename.lower(), pat.lower())
                    or f.rfilename.lower().startswith(pat.lower().rstrip("/") + "/")
                )
            elif not is_multi_gguf:
                should_check = True

            item.setCheckState(
                0, Qt.CheckState.Checked if should_check else Qt.CheckState.Unchecked
            )
            if should_check and preselect_target_item is None:
                preselect_target_item = item
            self.files_tree.addTopLevelItem(item)

        self.files_tree.setSortingEnabled(True)
        self.files_tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self._updating_checks = False

        if parsed.include_pattern and not parsed.preselected_file:
            self.file_filter_edit.setText(parsed.include_pattern)
        else:
            self.file_filter_edit.clear()
            self._apply_file_filter()

        if parsed.preselected_file and preselect_target_item is not None:
            self.files_tree.scrollToItem(preselect_target_item)

        self._update_selection_summary()
        self._refresh_destination_preview()

        if is_multi_gguf and not parsed.preselected_file and not parsed.include_pattern:
            self.statusBar().showMessage(
                f"Loaded {details.repo_id} — {gguf_count} GGUF quantizations found. Check the quant(s) you want to download."
            )
        else:
            self.statusBar().showMessage(f"Loaded {details.repo_id} ({len(details.files)} files).")

    def _rebuild_extension_chips(self, files: list[RepoFileInfo]) -> None:
        while self.chips_layout.count():
            child = self.chips_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not files:
            self.chips_container.setVisible(False)
            return

        counts = Counter(f.extension for f in files)
        top_exts = counts.most_common(7)
        if len(top_exts) <= 1:
            self.chips_container.setVisible(False)
            return

        lbl = QLabel("Quick filter:")
        lbl.setObjectName("MutedLabel")
        self.chips_layout.addWidget(lbl)

        chip_group = QButtonGroup(self.chips_container)
        chip_group.setExclusive(True)

        all_btn = QPushButton(f"All ({len(files)})")
        all_btn.setProperty("variant", "chip")
        all_btn.setCheckable(True)
        all_btn.setChecked(True)
        all_btn.clicked.connect(lambda: self._set_ext_chip_filter(""))
        chip_group.addButton(all_btn)
        self.chips_layout.addWidget(all_btn)

        for ext, cnt in top_exts:
            btn = QPushButton(f"{ext} ({cnt})")
            btn.setProperty("variant", "chip")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked=False, e=ext: self._set_ext_chip_filter(e))
            chip_group.addButton(btn)
            self.chips_layout.addWidget(btn)

        self.chips_layout.addStretch(1)
        self.chips_container.setVisible(True)

    def _set_ext_chip_filter(self, ext: str) -> None:
        self._active_ext_filter = ext
        self._apply_file_filter()

    def _apply_file_filter(self) -> None:
        raw_filter = self.file_filter_edit.text().strip().lower()
        has_glob = any(ch in raw_filter for ch in ("*", "?", "["))

        for i in range(self.files_tree.topLevelItemCount()):
            item = self.files_tree.topLevelItem(i)
            f: RepoFileInfo | None = item.data(0, PAYLOAD_ROLE)
            if f is None:
                continue

            ext_ok = (not self._active_ext_filter) or (f.extension == self._active_ext_filter)
            if not raw_filter:
                text_ok = True
            elif has_glob:
                text_ok = fnmatch.fnmatch(f.rfilename.lower(), raw_filter) or fnmatch.fnmatch(
                    f.filename.lower(), raw_filter
                )
            else:
                text_ok = raw_filter in f.rfilename.lower()

            item.setHidden(not (ext_ok and text_ok))

    def _on_file_row_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        # Clicking columns 1..3 toggles the row checkbox for convenience; column 0 handles checkbox click natively
        if column > 0:
            new_state = (
                Qt.CheckState.Unchecked
                if item.checkState(0) == Qt.CheckState.Checked
                else Qt.CheckState.Checked
            )
            item.setCheckState(0, new_state)

    def _on_file_item_changed(self, _item: QTreeWidgetItem, column: int) -> None:
        if column == 0 and not self._updating_checks:
            self._update_selection_summary()

    def _select_visible_files(self) -> None:
        self._updating_checks = True
        for i in range(self.files_tree.topLevelItemCount()):
            item = self.files_tree.topLevelItem(i)
            if not item.isHidden():
                item.setCheckState(0, Qt.CheckState.Checked)
        self._updating_checks = False
        self._update_selection_summary()

    def _select_all_files(self) -> None:
        self._updating_checks = True
        for i in range(self.files_tree.topLevelItemCount()):
            self.files_tree.topLevelItem(i).setCheckState(0, Qt.CheckState.Checked)
        self._updating_checks = False
        self._update_selection_summary()

    def _clear_file_selection(self) -> None:
        self._updating_checks = True
        for i in range(self.files_tree.topLevelItemCount()):
            self.files_tree.topLevelItem(i).setCheckState(0, Qt.CheckState.Unchecked)
        self._updating_checks = False
        self._update_selection_summary()

    def get_selected_files(self) -> list[RepoFileInfo]:
        selected: list[RepoFileInfo] = []
        for i in range(self.files_tree.topLevelItemCount()):
            item = self.files_tree.topLevelItem(i)
            if item.checkState(0) == Qt.CheckState.Checked:
                f: RepoFileInfo | None = item.data(0, PAYLOAD_ROLE)
                if f is not None:
                    selected.append(f)
        return selected

    def _update_selection_summary(self) -> None:
        total_count = self.files_tree.topLevelItemCount()
        selected = self.get_selected_files()
        sel_bytes = sum(max(0, f.size) for f in selected)
        self.selection_summary_lbl.setText(
            f"Selected: {len(selected)} / {total_count} files ({format_bytes(sel_bytes)})"
        )
        self.download_btn.setEnabled(len(selected) > 0 and self.current_repo is not None)
        self._refresh_destination_preview(selected_bytes=sel_bytes)

    # ------------------------------------------------------------------
    # Destination Settings & Disk Space Check
    # ------------------------------------------------------------------
    def _browse_destination(self) -> None:
        start_dir = self.dest_dir_edit.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Choose Download Destination Folder",
            start_dir,
        )
        if chosen:
            self.dest_dir_edit.setText(str(Path(chosen)))
            self._on_dest_settings_changed()

    def _on_dest_text_changed(self) -> None:
        self._dest_debounce_timer.start()

    def _open_destination_folder(self) -> None:
        dest_text = self.dest_dir_edit.text().strip() or self.config.download_dir
        self.config.download_dir = dest_text
        repo_id = self.current_repo.repo_id if self.current_repo else ""
        target = self.config.resolve_target_dir(repo_id) if repo_id else Path(self.config.download_dir)
        open_path = target if target.exists() else Path(self.config.download_dir)
        try:
            open_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Cannot Open Destination Folder",
                f"Could not create or access:\n{open_path}\n\n{exc}",
            )
            return
        self._open_path_in_explorer(open_path)

    @staticmethod
    def _open_path_in_explorer(path: Path) -> None:
        resolved = path if path.is_dir() else path.parent
        if not resolved.exists():
            resolved = resolved.parent
        if hasattr(os, "startfile"):
            try:
                os.startfile(str(resolved))  # type: ignore[attr-defined]
                return
            except OSError:
                pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved)))

    def _on_dest_settings_changed(self) -> None:
        self._dest_debounce_timer.stop()
        self.config.download_dir = self.dest_dir_edit.text().strip() or self.config.download_dir
        self.config.save_mode = str(self.save_mode_combo.currentData() or "local_dir")
        self.config.create_repo_subfolder = self.subfolder_chk.isChecked()
        self.config.include_owner_in_subfolder = self.owner_prefix_chk.isChecked()
        self.config.enable_xet = self.xet_chk.isChecked()
        self.config.clean_local_cache_on_complete = self.clean_cache_chk.isChecked()

        is_local = self.config.save_mode == "local_dir"
        self.subfolder_chk.setEnabled(is_local)
        self.owner_prefix_chk.setEnabled(is_local and self.config.create_repo_subfolder)
        self.clean_cache_chk.setEnabled(is_local)

        self.config.save()
        sel_bytes = sum(max(0, f.size) for f in self.get_selected_files())
        self._refresh_destination_preview(selected_bytes=sel_bytes)

    @staticmethod
    def _get_free_disk_bytes(target_path: Path) -> int | None:
        probe = target_path
        while not probe.exists() and probe.parent != probe:
            probe = probe.parent
        try:
            if probe.exists():
                return shutil.disk_usage(probe).free
        except OSError:
            pass
        return None

    def _refresh_destination_preview(self, selected_bytes: int = 0) -> None:
        repo_id = self.current_repo.repo_id if self.current_repo else "owner/repo-name"
        resolved = self.config.resolve_target_dir(repo_id)
        free_bytes = self._get_free_disk_bytes(resolved)

        prefix = "HF Cache Root" if self.config.save_mode == "hf_cache" else "Target Folder"
        free_str = f" • Free space: {format_bytes(free_bytes)}" if free_bytes is not None else ""

        if free_bytes is not None and selected_bytes > free_bytes:
            self.resolved_path_lbl.setObjectName("DiskWarnLabel")
            self.resolved_path_lbl.setText(
                f"⚠ Not enough disk space! Need {format_bytes(selected_bytes)}, only {format_bytes(free_bytes)} free at {resolved}"
            )
        else:
            self.resolved_path_lbl.setObjectName("DiskOkLabel")
            self.resolved_path_lbl.setText(f"{prefix}: {resolved}{free_str}")

        self.resolved_path_lbl.style().unpolish(self.resolved_path_lbl)
        self.resolved_path_lbl.style().polish(self.resolved_path_lbl)

    def _open_current_repo_in_browser(self) -> None:
        if not self.current_repo:
            return
        prefix = "datasets/" if self.current_repo.repo_type == "dataset" else ""
        url = f"https://huggingface.co/{prefix}{self.current_repo.repo_id}"
        QDesktopServices.openUrl(QUrl(url))

    # ------------------------------------------------------------------
    # Download Enqueue & Queue Management
    # ------------------------------------------------------------------
    def _on_download_selected_clicked(self) -> None:
        if self.current_repo is None:
            return
        selected_files = self.get_selected_files()
        if not selected_files:
            QMessageBox.information(self, "No Files Selected", "Check at least one file to download.")
            return

        dest_text = self.dest_dir_edit.text().strip()
        if not dest_text:
            QMessageBox.warning(self, "Missing Destination", "Choose a save location first.")
            return

        self.config.download_dir = dest_text
        self.config.save()

        target_dir = self.config.resolve_target_dir(self.current_repo.repo_id)
        sel_bytes = sum(max(0, f.size) for f in selected_files)
        free_bytes = self._get_free_disk_bytes(target_dir)

        if free_bytes is not None and sel_bytes > free_bytes:
            ans = QMessageBox.question(
                self,
                "Low Disk Space Warning",
                f"Selected files total {format_bytes(sel_bytes)}, which exceeds available disk space "
                f"({format_bytes(free_bytes)}).\n\nQueue download anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        if self.current_repo.gated and not self.config.get_effective_token():
            ans = QMessageBox.question(
                self,
                "Gated Repository Requires HF Token",
                f"'{self.current_repo.repo_id}' is marked as a Gated repository on Hugging Face, "
                "and no HF Token is currently configured.\n\nWould you like to add your HF Token first?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self._open_token_dialog()
                if not self.config.get_effective_token():
                    return

        revision = self.branch_combo.currentText().strip() or self.current_repo.revision or "main"
        job = self.download_manager.enqueue_job(
            repo_id=self.current_repo.repo_id,
            repo_type=self.current_repo.repo_type,
            revision=revision,
            files=selected_files,
            save_mode=self.config.save_mode,
            target_dir=target_dir,
            clean_cache_on_complete=self.config.clean_local_cache_on_complete,
            use_xet=self.config.enable_xet,
            force_download=self.force_dl_chk.isChecked(),
        )
        self.statusBar().showMessage(
            f"Queued {len(selected_files)} file(s) from {job.repo_id} -> {job.target_dir}",
            6000,
        )

    def _ensure_job_row(self, job: DownloadJob) -> QTreeWidgetItem:
        existing = self._job_tree_items.get(job.job_id)
        if existing is not None:
            return existing

        prefix = "[Dataset] " if job.repo_type == "dataset" else ""
        item = QTreeWidgetItem(
            [
                f"{prefix}{job.repo_id} @ {job.revision}",
                job.status.value,
                "",
                "--",
                "--",
                job.target_dir,
                "",
            ]
        )
        item.setData(0, PAYLOAD_ROLE, job.job_id)
        item.setSizeHint(0, QSize(0, 34))
        item.setSizeHint(6, QSize(210, 34))
        self.queue_tree.insertTopLevelItem(0, item)
        self._job_tree_items[job.job_id] = item

        # Overall job progress bar (vertically centered inside 34px row)
        pbar_wrap = QWidget()
        pbar_wrap.setStyleSheet("background: transparent;")
        pbar_layout = QHBoxLayout(pbar_wrap)
        pbar_layout.setContentsMargins(4, 0, 4, 0)
        pbar_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        pbar = QProgressBar()
        pbar.setRange(0, 1000)
        pbar.setValue(0)
        pbar_layout.addWidget(pbar)
        self.queue_tree.setItemWidget(item, 2, pbar_wrap)
        self._job_progress_bars[job.job_id] = pbar

        # Inline action buttons widget (vertically centered inside 34px row)
        actions_wrap = QWidget()
        actions_wrap.setStyleSheet("background: transparent;")
        actions_layout = QHBoxLayout(actions_wrap)
        actions_layout.setContentsMargins(4, 0, 4, 0)
        actions_layout.setSpacing(4)
        actions_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        pause_resume_btn = QPushButton("⏸ Pause")
        pause_resume_btn.setProperty("variant", "row_btn")
        pause_resume_btn.setFixedHeight(24)
        pause_resume_btn.clicked.connect(lambda: self._toggle_pause_resume_job(job.job_id))
        actions_layout.addWidget(pause_resume_btn, 1)
        self._job_pause_buttons[job.job_id] = pause_resume_btn

        cancel_btn = QPushButton("✕")
        cancel_btn.setToolTip("Cancel download")
        cancel_btn.setProperty("variant", "row_danger")
        cancel_btn.setFixedSize(26, 24)
        cancel_btn.clicked.connect(lambda: self.download_manager.cancel_job(job.job_id))
        actions_layout.addWidget(cancel_btn)
        self._job_cancel_buttons[job.job_id] = cancel_btn

        open_btn = QPushButton("📂")
        fm_name = "Finder" if sys.platform == "darwin" else "Explorer"
        open_btn.setToolTip(f"Open destination folder in {fm_name}")
        open_btn.setProperty("variant", "row_btn")
        open_btn.setFixedSize(28, 24)
        open_btn.clicked.connect(lambda: self._open_path_in_explorer(Path(job.target_dir)))
        actions_layout.addWidget(open_btn)

        self.queue_tree.setItemWidget(item, 6, actions_wrap)

        # Create child rows for per-file tracking
        eager_bars = len(job.files) <= 60
        for f_state in job.files:
            child = QTreeWidgetItem(
                [
                    f"  📄 {f_state.rfilename}",
                    f_state.status,
                    "",
                    "",
                    "",
                    format_bytes(f_state.size),
                    "",
                ]
            )
            child.setData(0, PAYLOAD_ROLE, job.job_id)
            child.setSizeHint(0, QSize(0, 26))
            item.addChild(child)
            key = (job.job_id, f_state.rfilename)
            self._file_tree_items[key] = child
            if eager_bars:
                self._attach_child_progress_bar(job.job_id, f_state, child)

        if len(job.files) <= 6:
            item.setExpanded(True)

        self._update_queue_title()
        return item

    def _attach_child_progress_bar(
        self,
        job_id: str,
        f_state: FileDownloadState,
        child_item: QTreeWidgetItem,
    ) -> QProgressBar:
        key = (job_id, f_state.rfilename)
        if key in self._file_progress_bars:
            return self._file_progress_bars[key]
        fpbar_wrap = QWidget()
        fpbar_wrap.setStyleSheet("background: transparent;")
        fpbar_layout = QHBoxLayout(fpbar_wrap)
        fpbar_layout.setContentsMargins(4, 0, 4, 0)
        fpbar_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        fpbar = QProgressBar()
        fpbar.setRange(0, 1000)
        fpbar.setValue(int(f_state.progress_ratio * 1000))
        fpbar_layout.addWidget(fpbar)
        self.queue_tree.setItemWidget(child_item, 2, fpbar_wrap)
        self._file_progress_bars[key] = fpbar
        return fpbar

    def _on_queue_item_expanded(self, item: QTreeWidgetItem) -> None:
        if item.parent() is not None:
            return
        job_id = item.data(0, PAYLOAD_ROLE)
        job = self.download_manager.get_job(job_id) if job_id else None
        if job is None:
            return
        for f_state in job.files:
            child = self._file_tree_items.get((job.job_id, f_state.rfilename))
            if child is not None:
                fpbar = self._attach_child_progress_bar(job.job_id, f_state, child)
                self._sync_single_file_row(f_state, child, fpbar)

    def _on_job_updated_ui(self, job_id: str) -> None:
        job = self.download_manager.get_job(job_id)
        if job is None:
            return

        item = self._ensure_job_row(job)
        done_cnt = job.completed_files_count
        total_cnt = len(job.files)

        colors = get_semantic_colors(self.config.theme_mode)
        if job.status == JobStatus.DOWNLOADING:
            status_text = f"Downloading ({done_cnt}/{total_cnt})"
            status_color = colors["info"]
            bar_state = "active"
        elif job.status == JobStatus.COMPLETED:
            status_text = f"✓ Completed ({total_cnt}/{total_cnt})"
            status_color = colors["success"]
            bar_state = "completed"
        elif job.status == JobStatus.PAUSED:
            status_text = f"⏸ Paused ({done_cnt}/{total_cnt})"
            status_color = colors["warning"]
            bar_state = "paused"
        elif job.status == JobStatus.FAILED:
            status_text = "✕ Failed (double-click)"
            status_color = colors["error"]
            bar_state = "failed"
        elif job.status == JobStatus.CANCELLED:
            status_text = "Cancelled"
            status_color = colors["muted"]
            bar_state = "failed"
        else:
            status_text = f"Queued ({done_cnt}/{total_cnt})"
            status_color = colors["queued"]
            bar_state = "active"

        item.setText(1, status_text)
        item.setForeground(1, QColor(status_color))
        item.setText(3, format_speed(job.speed_bps) if job.status == JobStatus.DOWNLOADING else "--")
        item.setText(4, format_eta(job.eta_seconds) if job.status == JobStatus.DOWNLOADING else "--")

        if job.error_message:
            for col in range(6):
                item.setToolTip(col, f"Error:\n{job.error_message}")

        pbar = self._job_progress_bars.get(job_id)
        if pbar is not None:
            pct_1000 = int(round(job.progress_ratio * 1000))
            pbar.setValue(pct_1000)
            pbar.setFormat(
                f"{job.progress_ratio * 100:.1f}%  ({format_bytes(job.downloaded_bytes)} / {format_bytes(job.total_bytes)})"
            )
            if pbar.property("state") != bar_state:
                pbar.setProperty("state", bar_state)
                pbar.style().unpolish(pbar)
                pbar.style().polish(pbar)

        pr_btn = self._job_pause_buttons.get(job_id)
        cancel_btn = self._job_cancel_buttons.get(job_id)
        if pr_btn is not None:
            if job.status in (JobStatus.DOWNLOADING, JobStatus.QUEUED):
                pr_btn.setText("⏸ Pause")
                pr_btn.setEnabled(True)
            elif job.status in (JobStatus.PAUSED, JobStatus.FAILED, JobStatus.CANCELLED):
                pr_btn.setText("▶ Resume" if job.status == JobStatus.PAUSED else "↻ Retry")
                pr_btn.setEnabled(True)
            else:
                pr_btn.setText("✓ Done")
                pr_btn.setEnabled(False)

        if cancel_btn is not None:
            cancel_btn.setEnabled(job.status not in (JobStatus.COMPLETED, JobStatus.CANCELLED))

        # Sync per-file child items
        for f_state in job.files:
            key = (job.job_id, f_state.rfilename)
            child = self._file_tree_items.get(key)
            if child is not None:
                fpbar = self._file_progress_bars.get(key)
                self._sync_single_file_row(f_state, child, fpbar)

        self._update_queue_title()

        if job.status == JobStatus.COMPLETED:
            self.statusBar().showMessage(f"✓ Download completed: {job.repo_id} -> {job.target_dir}", 8000)
        elif job.status == JobStatus.FAILED and job.error_message:
            self.statusBar().showMessage(f"✕ Download failed ({job.repo_id}): {job.error_message}", 10000)

    @staticmethod
    def _sync_single_file_row(
        f_state: FileDownloadState,
        child: QTreeWidgetItem,
        fpbar: QProgressBar | None,
    ) -> None:
        child.setText(1, f_state.status)
        child.setText(5, format_bytes(f_state.size))
        if f_state.local_path:
            child.setToolTip(0, f_state.local_path)
        if f_state.error:
            child.setToolTip(1, f_state.error)

        if fpbar is not None:
            fpbar.setValue(int(round(f_state.progress_ratio * 1000)))
            fpbar.setFormat(
                f"{f_state.progress_ratio * 100:.0f}% ({format_bytes(f_state.bytes_downloaded)} / {format_bytes(f_state.size)})"
            )
            f_bar_state = (
                "completed"
                if f_state.status == "Completed"
                else "paused"
                if f_state.status == "Paused"
                else "failed"
                if f_state.status in ("Failed", "Cancelled")
                else "active"
            )
            if fpbar.property("state") != f_bar_state:
                fpbar.setProperty("state", f_bar_state)
                fpbar.style().unpolish(fpbar)
                fpbar.style().polish(fpbar)

    def _toggle_pause_resume_job(self, job_id: str) -> None:
        job = self.download_manager.get_job(job_id)
        if job is None:
            return
        if job.status in (JobStatus.DOWNLOADING, JobStatus.QUEUED):
            self.download_manager.pause_job(job_id)
        elif job.status in (JobStatus.PAUSED, JobStatus.FAILED, JobStatus.CANCELLED):
            self.download_manager.resume_job(job_id)

    def _selected_queue_job_id(self) -> str | None:
        items = self.queue_tree.selectedItems()
        if not items:
            return None
        return items[0].data(0, PAYLOAD_ROLE)

    def _pause_selected_job(self) -> None:
        jid = self._selected_queue_job_id()
        if jid:
            self.download_manager.pause_job(jid)

    def _resume_selected_job(self) -> None:
        jid = self._selected_queue_job_id()
        if jid:
            self.download_manager.resume_job(jid)

    def _cancel_selected_job(self) -> None:
        jid = self._selected_queue_job_id()
        if jid:
            self.download_manager.cancel_job(jid)

    def _remove_job_ui(self, job_id: str) -> None:
        self.download_manager.remove_job(job_id)
        item = self._job_tree_items.pop(job_id, None)
        self._job_progress_bars.pop(job_id, None)
        self._job_pause_buttons.pop(job_id, None)
        self._job_cancel_buttons.pop(job_id, None)
        stale_keys = [k for k in self._file_tree_items if k[0] == job_id]
        for k in stale_keys:
            self._file_tree_items.pop(k, None)
            self._file_progress_bars.pop(k, None)
        if item is not None:
            idx = self.queue_tree.indexOfTopLevelItem(item)
            if idx >= 0:
                self.queue_tree.takeTopLevelItem(idx)
        self._update_queue_title()

    def _clear_finished_jobs(self) -> None:
        to_remove: list[str] = []
        for job in self.download_manager.jobs:
            if job.status in (JobStatus.COMPLETED, JobStatus.CANCELLED, JobStatus.FAILED):
                to_remove.append(job.job_id)

        self.download_manager.clear_finished_jobs()
        for jid in to_remove:
            item = self._job_tree_items.pop(jid, None)
            self._job_progress_bars.pop(jid, None)
            self._job_pause_buttons.pop(jid, None)
            self._job_cancel_buttons.pop(jid, None)
            stale_keys = [k for k in self._file_tree_items if k[0] == jid]
            for k in stale_keys:
                self._file_tree_items.pop(k, None)
                self._file_progress_bars.pop(k, None)
            if item is not None:
                idx = self.queue_tree.indexOfTopLevelItem(item)
                if idx >= 0:
                    self.queue_tree.takeTopLevelItem(idx)

        self._update_queue_title()

    def _on_queue_item_double_clicked(self, item: QTreeWidgetItem) -> None:
        jid = item.data(0, PAYLOAD_ROLE)
        job = self.download_manager.get_job(jid) if jid else None
        if job is None:
            return
        if job.status == JobStatus.FAILED and job.error_message:
            QMessageBox.warning(self, f"Download Error — {job.repo_id}", job.error_message)
        elif Path(job.target_dir).exists():
            self._open_path_in_explorer(Path(job.target_dir))

    def _update_queue_title(self) -> None:
        all_jobs = self.download_manager.jobs
        active = sum(1 for j in all_jobs if j.status in (JobStatus.DOWNLOADING, JobStatus.QUEUED))
        if active:
            self.queue_title_lbl.setText(f"Download Queue ({len(all_jobs)} total • {active} active)")
        else:
            self.queue_title_lbl.setText(f"Download Queue ({len(all_jobs)})")

    # ------------------------------------------------------------------
    # Clean Shutdown
    # ------------------------------------------------------------------
    def closeEvent(self, event: Any) -> None:
        has_active = any(
            j.status == JobStatus.DOWNLOADING for j in self.download_manager.jobs
        )
        if has_active:
            ans = QMessageBox.question(
                self,
                "Download in Progress",
                "A download is currently active. Pause it and exit?\n"
                "(Partial progress is saved on disk so you can resume next time.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        self._dest_debounce_timer.stop()
        try:
            self.config.save()
        except OSError:
            pass
        self.download_manager.shutdown()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # Right-Click Context Menus for Trees
    # ------------------------------------------------------------------
    def _on_search_context_menu(self, pos: QPoint) -> None:
        item = self.search_tree.itemAt(pos)
        if item is None:
            return
        payload: RepoSearchResult | None = item.data(0, PAYLOAD_ROLE)
        if payload is None:
            return

        menu = QMenu(self)
        act_load = menu.addAction("Fetch Files")
        act_copy = menu.addAction("Copy Repository ID")
        act_open = menu.addAction("Open on Hugging Face ↗")

        chosen = menu.exec(self.search_tree.viewport().mapToGlobal(pos))
        if chosen == act_load:
            self._on_search_item_clicked(item)
        elif chosen == act_copy:
            QApplication.clipboard().setText(payload.repo_id)
        elif chosen == act_open:
            prefix = "datasets/" if payload.repo_type == "dataset" else ""
            QDesktopServices.openUrl(QUrl(f"https://huggingface.co/{prefix}{payload.repo_id}"))

    def _on_files_context_menu(self, pos: QPoint) -> None:
        item = self.files_tree.itemAt(pos)
        selected_rows = self.files_tree.selectedItems()
        if item is not None and item not in selected_rows:
            selected_rows = [item]
        if not selected_rows:
            return

        menu = QMenu(self)
        act_check = menu.addAction(f"Check ({len(selected_rows)})")
        act_uncheck = menu.addAction(f"Uncheck ({len(selected_rows)})")
        menu.addSeparator()
        act_copy = menu.addAction("Copy File Path")

        chosen = menu.exec(self.files_tree.viewport().mapToGlobal(pos))
        if chosen in (act_check, act_uncheck):
            state = Qt.CheckState.Checked if chosen == act_check else Qt.CheckState.Unchecked
            self._updating_checks = True
            for r in selected_rows:
                r.setCheckState(0, state)
            self._updating_checks = False
            self._update_selection_summary()
        elif chosen == act_copy and item is not None:
            f: RepoFileInfo | None = item.data(0, PAYLOAD_ROLE)
            if f is not None:
                QApplication.clipboard().setText(f.rfilename)

    def _on_queue_context_menu(self, pos: QPoint) -> None:
        item = self.queue_tree.itemAt(pos)
        if item is None:
            return
        jid = item.data(0, PAYLOAD_ROLE)
        job = self.download_manager.get_job(jid) if jid else None
        if job is None:
            return

        menu = QMenu(self)
        act_pause = None
        act_resume = None
        if job.status in (JobStatus.DOWNLOADING, JobStatus.QUEUED):
            act_pause = menu.addAction("⏸ Pause Download")
        elif job.status in (JobStatus.PAUSED, JobStatus.FAILED, JobStatus.CANCELLED):
            act_resume = menu.addAction("▶ Resume / Retry Download")

        act_cancel = None
        if job.status not in (JobStatus.COMPLETED, JobStatus.CANCELLED):
            act_cancel = menu.addAction("✕ Cancel Download")

        act_remove = None
        if job.status in (JobStatus.COMPLETED, JobStatus.CANCELLED, JobStatus.FAILED, JobStatus.PAUSED):
            act_remove = menu.addAction("Remove from Queue")

        menu.addSeparator()
        act_open = menu.addAction("📂 Open Destination Folder")
        act_copy = menu.addAction("Copy Destination Path")

        chosen = menu.exec(self.queue_tree.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == act_pause:
            self.download_manager.pause_job(job.job_id)
        elif chosen == act_resume:
            self.download_manager.resume_job(job.job_id)
        elif chosen == act_cancel:
            self.download_manager.cancel_job(job.job_id)
        elif chosen == act_remove:
            self._remove_job_ui(job.job_id)
        elif chosen == act_open:
            self._open_path_in_explorer(Path(job.target_dir))
        elif chosen == act_copy:
            QApplication.clipboard().setText(job.target_dir)


def run_gui_app(argv: list[str] | None = None) -> int:
    """Launch the PySide6 GUI application (supports --smoke-test for automated EXE verification)."""
    import argparse
    import sys

    args_list = list(sys.argv[1:] if argv is None else argv)
    arg_parser = argparse.ArgumentParser(add_help=False)
    arg_parser.add_argument("--smoke-test", action="store_true")
    arg_parser.add_argument("--smoke-out", type=str, default="")
    arg_parser.add_argument("--smoke-screenshot", type=str, default="")
    arg_parser.add_argument("--smoke-download-dir", type=str, default="")
    parsed_args, qt_args = arg_parser.parse_known_args(args_list)

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")

    loaded_config = AppConfig.load()
    apply_theme(app, loaded_config.theme_mode)

    window = MainWindow(config=loaded_config, auto_initial_search=not parsed_args.smoke_test)
    window.show()

    if parsed_args.smoke_test:
        def run_live_smoke() -> None:
            import huggingface_hub.file_download as hf_fd
            from huggingface_hub.utils._runtime import is_httpx2_available

            dl_ok = None
            downloaded_files: list[str] = []
            if parsed_args.smoke_download_dir:
                dl_target = Path(parsed_args.smoke_download_dir)
                results = window.hf_service.search_repos(query="Llama-3.2", repo_type="model", limit=12)
                window._populate_search_results(results)
                details = window.hf_service.fetch_repo_details(
                    repo_id="hf-internal-testing/tiny-random-gpt2",
                    repo_type="model",
                )
                window._apply_loaded_repo(
                    details,
                    ParsedRepoInput(repo_id=details.repo_id, repo_type=details.repo_type),
                )
                pick = [f for f in details.files if f.rfilename in ("config.json", "model.safetensors")]
                job = window.download_manager.enqueue_job(
                    repo_id=details.repo_id,
                    repo_type=details.repo_type,
                    revision=details.revision,
                    files=pick,
                    save_mode="local_dir",
                    target_dir=dl_target,
                    use_xet=False,
                )
                import time as _t

                deadline = _t.time() + 25
                while _t.time() < deadline and job.status not in (
                    JobStatus.COMPLETED,
                    JobStatus.FAILED,
                    JobStatus.CANCELLED,
                ):
                    app.processEvents()
                    _t.sleep(0.05)
                app.processEvents()
                dl_ok = job.status == JobStatus.COMPLETED
                downloaded_files = [str(p.name) for p in dl_target.iterdir() if p.is_file()]

            payload = {
                "status": "ok" if (dl_ok is not False) else "download_failed",
                "app": __app_name__,
                "version": __version__,
                "frozen": bool(getattr(sys, "frozen", False)),
                "httpx2_available": bool(is_httpx2_available()),
                "xet_available": bool(hf_fd.is_xet_available()),
                "live_download_ok": dl_ok,
                "downloaded_files": downloaded_files,
                "window_visible": bool(window.isVisible()),
                "width": window.width(),
                "height": window.height(),
            }
            if parsed_args.smoke_screenshot:
                shot_path = Path(parsed_args.smoke_screenshot)
                shot_path.parent.mkdir(parents=True, exist_ok=True)
                window.grab().save(str(shot_path), "PNG")
                payload["screenshot"] = str(shot_path)

            if parsed_args.smoke_out:
                out_path = Path(parsed_args.smoke_out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

            window.download_manager.shutdown()
            app.quit()

        QTimer.singleShot(300, run_live_smoke)

    return app.exec()
