"""Portable configuration management for HF Hub Downloader."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


CONFIG_FILENAME = "hf_downloader_config.json"


def get_executable_dir() -> Path:
    """Return the folder containing the standalone binary/.app (or project root in dev)."""
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        # On macOS, frozen executables live inside <App>.app/Contents/MacOS/<exe>
        for parent in exe_path.parents:
            if parent.suffix.lower() == ".app":
                return parent.parent
        return exe_path.parent
    return Path(__file__).resolve().parents[2]


def _is_dir_writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def resolve_config_path(
    custom_path: Path | None = None,
    *,
    platform_override: str | None = None,
    exe_dir_override: Path | None = None,
) -> Path:
    """Resolve settings file path across Windows (portable next to .exe) and macOS (Application Support)."""
    if custom_path is not None:
        return custom_path

    plat = platform_override or sys.platform
    exe_dir = exe_dir_override or get_executable_dir()
    portable_path = exe_dir / CONFIG_FILENAME

    # On macOS, prefer ~/Library/Application Support/HFHubDownloader unless a portable config
    # file was explicitly placed next to the .app bundle on a writable external volume.
    if plat == "darwin":
        if portable_path.exists() and _is_dir_writable(exe_dir):
            return portable_path
        mac_dir = Path.home() / "Library" / "Application Support" / "HFHubDownloader"
        mac_dir.mkdir(parents=True, exist_ok=True)
        return mac_dir / CONFIG_FILENAME

    if portable_path.exists() or _is_dir_writable(exe_dir):
        return portable_path

    appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if appdata:
        fallback_dir = Path(appdata) / "HFHubDownloader"
    else:
        fallback_dir = Path.home() / ".config" / "hf_hub_downloader"
    fallback_dir.mkdir(parents=True, exist_ok=True)
    return fallback_dir / CONFIG_FILENAME


def default_download_dir() -> str:
    downloads = Path.home() / "Downloads" / "HuggingFace"
    return str(downloads)


@dataclass
class AppConfig:
    """User preferences persisted across launches."""

    download_dir: str = field(default_factory=default_download_dir)
    # "local_dir" = Clean Local Folder (real files, no symlinks)
    # "hf_cache"  = Hugging Face central/custom Hub cache layout
    save_mode: str = "local_dir"
    create_repo_subfolder: bool = True
    include_owner_in_subfolder: bool = False
    clean_local_cache_on_complete: bool = False
    enable_xet: bool = False
    check_updates_on_startup: bool = True
    theme_mode: str = "dark"
    remember_token: bool = False
    saved_token: str = ""
    ignore_system_token: bool = False
    recent_repos: list[dict[str, str]] = field(default_factory=list)

    # Non-persisted session token (used when remember_token is False)
    _session_token: str = field(default="", repr=False, compare=False)

    def has_explicit_token(self) -> bool:
        return bool((self._session_token or self.saved_token).strip())

    def get_system_token(self) -> str | None:
        try:
            from huggingface_hub import get_token

            sys_token = get_token()
            return sys_token.strip() if sys_token else None
        except Exception:
            return None

    def is_using_system_token(self) -> bool:
        return (
            not self.has_explicit_token()
            and not self.ignore_system_token
            and bool(self.get_system_token())
        )

    def get_effective_token(self) -> str | None:
        """Return explicit GUI token if entered, otherwise check system HF token unless cleared."""
        token = (self._session_token or self.saved_token).strip()
        if token:
            return token
        if self.ignore_system_token:
            return None
        return self.get_system_token()

    def set_token(self, token: str, remember: bool) -> None:
        cleaned = token.strip()
        if cleaned:
            self.ignore_system_token = False
            self.remember_token = remember
            self._session_token = cleaned
            self.saved_token = cleaned if remember else ""
        else:
            self.ignore_system_token = True
            self.remember_token = False
            self._session_token = ""
            self.saved_token = ""

    def resolve_target_dir(self, repo_id: str) -> Path:
        """Compute exact destination path for a given repo_id based on current settings."""
        base = Path(self.download_dir).expanduser()
        if self.save_mode == "hf_cache":
            return base
        if not self.create_repo_subfolder:
            return base

        parts = [p for p in repo_id.strip("/").split("/") if p]
        if len(parts) >= 2:
            owner, repo_name = parts[0], parts[1]
            folder_name = f"{owner}--{repo_name}" if self.include_owner_in_subfolder else repo_name
        elif parts:
            folder_name = parts[0]
        else:
            folder_name = "downloaded_repo"
        return base / folder_name

    def add_recent_repo(self, repo_id: str, repo_type: str) -> None:
        entry = {"repo_id": repo_id, "repo_type": repo_type}
        self.recent_repos = [
            r for r in self.recent_repos
            if not (r.get("repo_id") == repo_id and r.get("repo_type") == repo_type)
        ]
        self.recent_repos.insert(0, entry)
        self.recent_repos = self.recent_repos[:15]

    def to_json_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("_session_token", None)
        if not self.remember_token:
            data["saved_token"] = ""
        return data

    def save(self, custom_path: Path | None = None) -> Path:
        path = resolve_config_path(custom_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_json_dict(), indent=2)
        tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(tmp_path, path)
        finally:
            tmp_path.unlink(missing_ok=True)
        return path

    @classmethod
    def load(cls, custom_path: Path | None = None) -> AppConfig:
        path = resolve_config_path(custom_path)
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls()
            allowed_keys = {
                "download_dir",
                "save_mode",
                "create_repo_subfolder",
                "include_owner_in_subfolder",
                "clean_local_cache_on_complete",
                "enable_xet",
                "check_updates_on_startup",
                "theme_mode",
                "remember_token",
                "saved_token",
                "ignore_system_token",
                "recent_repos",
            }
            filtered = {k: v for k, v in raw.items() if k in allowed_keys}
            cfg = cls(**filtered)
            if cfg.save_mode not in ("local_dir", "hf_cache"):
                cfg.save_mode = "local_dir"
            if cfg.theme_mode not in ("dark", "light"):
                cfg.theme_mode = "dark"
            if cfg.remember_token and cfg.saved_token:
                cfg._session_token = cfg.saved_token
            return cfg
        except Exception:
            return cls()
