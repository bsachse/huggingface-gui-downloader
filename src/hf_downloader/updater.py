"""GitHub Releases update checker and SHA-256 verified in-place Windows EXE updater."""

from __future__ import annotations

import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import httpx2
from packaging.version import InvalidVersion, Version

from . import __version__


GITHUB_REPO = "bsachse/huggingface-gui-downloader"
LATEST_RELEASE_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"
EXE_ASSET_NAME = "HFHubDownloader.exe"
SHA256_ASSET_NAME = "HFHubDownloader.exe.sha256"

_TRUSTED_HOSTS = {
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}


@dataclass(frozen=True)
class UpdateInfo:
    """Metadata returned by checking GitHub Releases."""

    current_version: str
    latest_version: str
    update_available: bool
    release_url: str = RELEASES_PAGE_URL
    release_notes: str = ""
    published_at: str | None = None
    exe_url: str | None = None
    exe_size: int = 0
    sha256_url: str | None = None
    no_releases_yet: bool = False


def _is_trusted_github_https_url(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return False
    return host in _TRUSTED_HOSTS or host.endswith(".githubusercontent.com")


def normalize_version_str(raw: str) -> str:
    cleaned = (raw or "").strip()
    if cleaned.lower().startswith("v"):
        cleaned = cleaned[1:].strip()
    return cleaned or "0.0.0"


def is_newer_version(latest_tag: str, current_version: str = __version__) -> bool:
    """Return True strictly when latest_tag represents a higher release version than current_version."""
    lat_str = normalize_version_str(latest_tag)
    cur_str = normalize_version_str(current_version)
    try:
        return Version(lat_str) > Version(cur_str)
    except InvalidVersion:
        lat_parts = [int(p) for p in re.findall(r"\d+", lat_str)]
        cur_parts = [int(p) for p in re.findall(r"\d+", cur_str)]
        return lat_parts > cur_parts


def cleanup_old_executable(exe_path: Path | None = None) -> None:
    """Delete leftover .exe.old / .exe.download files from a prior self-update."""
    if exe_path is None:
        if not getattr(sys, "frozen", False):
            return
        exe_path = Path(sys.executable).resolve()

    for suffix in (".old", ".download"):
        candidate = exe_path.with_name(f"{exe_path.name}{suffix}")
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass


def check_for_updates(
    current_version: str = __version__,
    timeout: float = 8.0,
) -> UpdateInfo:
    """Query GitHub Releases for the latest published version."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"HuggingFaceGUIDownloader/{current_version}",
    }
    resp = httpx2.get(
        LATEST_RELEASE_API_URL,
        headers=headers,
        follow_redirects=True,
        timeout=timeout,
    )
    if resp.status_code == 404:
        return UpdateInfo(
            current_version=current_version,
            latest_version=current_version,
            update_available=False,
            release_url=RELEASES_PAGE_URL,
            no_releases_yet=True,
        )
    if resp.status_code == 403:
        raise RuntimeError("GitHub API rate limit reached. Try again later or open the Releases page directly.")
    resp.raise_for_status()

    data = resp.json()
    tag_name = str(data.get("tag_name") or "").strip()
    latest_ver = normalize_version_str(tag_name) or current_version
    html_url = str(data.get("html_url") or RELEASES_PAGE_URL)
    if not _is_trusted_github_https_url(html_url):
        html_url = RELEASES_PAGE_URL

    body = str(data.get("body") or "").strip()
    published_raw = str(data.get("published_at") or "").strip()
    published_date = published_raw[:10] if len(published_raw) >= 10 else (published_raw or None)

    exe_url: str | None = None
    exe_size = 0
    sha256_url: str | None = None

    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        dl_url = str(asset.get("browser_download_url") or "")
        if not _is_trusted_github_https_url(dl_url):
            continue
        if name.lower() == EXE_ASSET_NAME.lower():
            exe_url = dl_url
            exe_size = int(asset.get("size") or 0)
        elif name.lower() == SHA256_ASSET_NAME.lower():
            sha256_url = dl_url

    newer = is_newer_version(tag_name, current_version) if tag_name else False
    return UpdateInfo(
        current_version=current_version,
        latest_version=latest_ver,
        update_available=newer,
        release_url=html_url,
        release_notes=body,
        published_at=published_date,
        exe_url=exe_url,
        exe_size=exe_size,
        sha256_url=sha256_url,
    )


def _fetch_expected_sha256(sha256_url: str, timeout: float = 10.0) -> str:
    if not _is_trusted_github_https_url(sha256_url):
        raise ValueError("Untrusted SHA-256 asset URL.")
    resp = httpx2.get(
        sha256_url,
        headers={"User-Agent": f"HuggingFaceGUIDownloader/{__version__}"},
        follow_redirects=True,
        timeout=timeout,
    )
    resp.raise_for_status()
    match = re.search(r"\b([a-fA-F0-9]{64})\b", resp.text)
    if not match:
        raise ValueError("Could not parse a valid 64-character SHA-256 digest from release checksum file.")
    return match.group(1).lower()


def apply_self_update(
    info: UpdateInfo,
    *,
    target_exe: Path | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
    timeout: float = 60.0,
) -> Path:
    """Download new HFHubDownloader.exe, verify SHA-256 & PE header, and atomically swap on Windows."""
    if not info.exe_url or not _is_trusted_github_https_url(info.exe_url):
        raise ValueError("Release does not contain a trusted HFHubDownloader.exe download asset.")

    if target_exe is None:
        if not getattr(sys, "frozen", False):
            raise RuntimeError(
                "In-place EXE self-update is only available in the standalone HFHubDownloader.exe build. "
                "When running from source, run 'git pull' instead."
            )
        target_exe = Path(sys.executable).resolve()

    expected_sha256: str | None = None
    if info.sha256_url:
        expected_sha256 = _fetch_expected_sha256(info.sha256_url)

    staging_path = target_exe.with_name(f"{target_exe.name}.download")
    backup_path = target_exe.with_name(f"{target_exe.name}.old")
    staging_path.unlink(missing_ok=True)

    hasher = hashlib.sha256()
    downloaded = 0
    first_chunk = b""

    try:
        with httpx2.stream(
            "GET",
            info.exe_url,
            headers={"User-Agent": f"HuggingFaceGUIDownloader/{__version__}"},
            follow_redirects=True,
            timeout=timeout,
        ) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("Content-Length") or info.exe_size or 0)
            with staging_path.open("wb") as out_f:
                for chunk in resp.iter_bytes(chunk_size=512 * 1024):
                    if not chunk:
                        continue
                    if not first_chunk:
                        first_chunk = chunk[:2]
                    out_f.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)
                    if progress_cb is not None:
                        progress_cb(downloaded, total)

        if downloaded < 1024 or first_chunk != b"MZ":
            raise ValueError("Downloaded update is not a valid Windows executable (missing MZ header).")

        actual_sha256 = hasher.hexdigest().lower()
        if expected_sha256 and actual_sha256 != expected_sha256:
            raise ValueError(
                f"SHA-256 checksum mismatch (expected {expected_sha256[:12]}..., got {actual_sha256[:12]}...). "
                "Update aborted for your safety."
            )

        backup_path.unlink(missing_ok=True)
        os.replace(target_exe, backup_path)
        try:
            os.replace(staging_path, target_exe)
        except Exception:
            # Roll back immediately so the user's existing executable remains intact
            if backup_path.exists() and not target_exe.exists():
                os.replace(backup_path, target_exe)
            raise

        return target_exe
    except Exception:
        staging_path.unlink(missing_ok=True)
        raise
