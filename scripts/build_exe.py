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
    for stale in list(dist_dir.glob("*.old*.exe")) + list(dist_dir.glob("*.exe.old")):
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


def _read_package_version(project_root: Path) -> str:
    init_py = project_root / "src" / "hf_downloader" / "__init__.py"
    for line in init_py.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "1.0.0"


def _write_windows_version_file(build_dir: Path, version_str: str) -> Path:
    """Generate a Windows PE VSVersionInfo resource file for HFHubDownloader.exe."""
    parts = [int(p) if p.isdigit() else 0 for p in version_str.split(".")[:4]]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts[:4])
    ver_dotted = ".".join(str(x) for x in ver_tuple)

    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', 'Open Source (MIT License)'),
        StringStruct('FileDescription', 'Hugging Face GUI Downloader - Models & Datasets'),
        StringStruct('FileVersion', '{ver_dotted}'),
        StringStruct('InternalName', 'HFHubDownloader'),
        StringStruct('LegalCopyright', 'Copyright (c) bsachse. Licensed under MIT.'),
        StringStruct('OriginalFilename', 'HFHubDownloader.exe'),
        StringStruct('ProductName', 'Hugging Face GUI Downloader'),
        StringStruct('ProductVersion', '{version_str}')])
      ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    build_dir.mkdir(parents=True, exist_ok=True)
    version_file = build_dir / "file_version_info.txt"
    version_file.write_text(content, encoding="utf-8")

    # Validate syntax immediately before starting full PyInstaller run
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    load_version_info_from_text_file(str(version_file))
    return version_file


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    icon_path = build_ico(project_root / "assets" / "app_icon.ico")
    entry_script = project_root / "main.py"
    dist_dir = project_root / "dist"
    build_dir = project_root / "build"

    version_str = _read_package_version(project_root)
    version_file = _write_windows_version_file(build_dir, version_str)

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
        "--version-file",
        str(version_file),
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
