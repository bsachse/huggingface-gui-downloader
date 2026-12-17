"""Repeatable build script to compile HFHubDownloader.exe as a standalone portable executable."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from generate_icon import build_ico


def _prepare_output_exe(dist_dir: Path, exe_name: str = "HFHubDownloader.exe") -> None:
    """Clean up stale .old binaries and safely move aside a currently running .exe on Windows."""
    if not dist_dir.exists():
        return
    for stale in dist_dir.glob("*.old*.exe"):
        try:
            stale.unlink()
        except OSError:
            pass

    target = dist_dir / exe_name
    if not target.exists():
        return
    try:
        target.unlink()
    except PermissionError:
        backup = dist_dir / f"HFHubDownloader.old.{int(time.time())}.exe"
        os.replace(target, backup)
        print(
            f"Note: {exe_name} is currently running; moved running binary to {backup.name} "
            f"so the new {exe_name} can be written cleanly."
        )


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    icon_path = build_ico(project_root / "assets" / "app_icon.ico")
    entry_script = project_root / "main.py"
    dist_dir = project_root / "dist"
    build_dir = project_root / "build"

    _prepare_output_exe(dist_dir)
    clean_requested = "--clean" in sys.argv

    excluded_modules = [
        "tkinter",
        "_tkinter",
        "pytest",
        "PIL",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtXml",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtDesigner",
        "PySide6.QtHelp",
        "PySide6.QtPrintSupport",
        "PySide6.QtUiTools",
        "PySide6.QtStateMachine",
        "PySide6.QtConcurrent",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        *(["--clean"] if clean_requested else []),
        "--onefile",
        "--windowed",
        "--name",
        "HFHubDownloader",
        "--icon",
        str(icon_path),
        "--paths",
        str(project_root / "src"),
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir),
        "--specpath",
        str(build_dir),
        "--collect-binaries",
        "hf_xet",
        "--hidden-import",
        "hf_xet",
        "--copy-metadata",
        "huggingface-hub",
        "--copy-metadata",
        "httpx2",
        "--copy-metadata",
        "httpcore2",
        "--copy-metadata",
        "hf-xet",
        "--copy-metadata",
        "tqdm",
        "--copy-metadata",
        "filelock",
        "--copy-metadata",
        "fsspec",
        "--copy-metadata",
        "packaging",
        "--copy-metadata",
        "pyyaml",
    ]

    for mod in excluded_modules:
        cmd.extend(["--exclude-module", mod])

    cmd.append(str(entry_script))

    print("Running PyInstaller build...")
    result = subprocess.run(cmd, cwd=str(project_root), check=False)
    if result.returncode != 0:
        print(f"PyInstaller failed with exit code {result.returncode}", file=sys.stderr)
        return result.returncode

    exe_path = dist_dir / "HFHubDownloader.exe"
    if exe_path.is_file():
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        print(f"SUCCESS: Built standalone portable executable: {exe_path} ({size_mb:.1f} MB)")
        return 0

    print("ERROR: Expected output HFHubDownloader.exe was not found.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
