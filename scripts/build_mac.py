"""Repeatable macOS build script to compile HuggingFaceGUI.app and package a drag-to-Applications .dmg."""

from __future__ import annotations

import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from generate_icon import build_icns


APP_BUNDLE_NAME = "HuggingFaceGUI"
BUNDLE_IDENTIFIER = "com.bsachse.huggingface-gui-downloader"


def _read_package_version(project_root: Path) -> str:
    init_py = project_root / "src" / "hf_downloader" / "__init__.py"
    for line in init_py.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "1.0.0"


def _patch_info_plist(app_path: Path, version_str: str) -> None:
    plist_path = app_path / "Contents" / "Info.plist"
    if not plist_path.is_file():
        return
    with plist_path.open("rb") as f:
        data = plistlib.load(f)

    data["CFBundleDisplayName"] = "Hugging Face GUI Downloader"
    data["CFBundleName"] = "Hugging Face GUI"
    data["CFBundleIdentifier"] = BUNDLE_IDENTIFIER
    data["CFBundleShortVersionString"] = version_str
    data["CFBundleVersion"] = version_str
    data["NSHighResolutionCapable"] = True
    data["LSMinimumSystemVersion"] = "12.0"

    with plist_path.open("wb") as f:
        plistlib.dump(data, f)


def _adhoc_codesign(app_path: Path) -> None:
    """Apply ad-hoc signature required by Apple Silicon macOS to execute local/unsigned bundles cleanly."""
    if shutil.which("codesign") is None:
        return
    print(f"Applying ad-hoc signature to {app_path.name}...")
    subprocess.run(
        ["codesign", "--force", "--deep", "--sign", "-", str(app_path)],
        check=True,
    )


def _build_dmg(app_path: Path, dmg_path: Path) -> Path:
    """Package HuggingFaceGUI.app alongside an /Applications symlink inside a compressed UDZO .dmg."""
    dmg_path.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="hf_gui_dmg_") as stage_raw:
        stage_dir = Path(stage_raw)
        staged_app = stage_dir / app_path.name
        shutil.copytree(app_path, staged_app, symlinks=True)
        os.symlink("/Applications", stage_dir / "Applications")

        print(f"Creating compressed macOS disk image: {dmg_path.name}...")
        subprocess.run(
            [
                "hdiutil",
                "create",
                "-volname",
                "Hugging Face GUI Downloader",
                "-srcfolder",
                str(stage_dir),
                "-ov",
                "-format",
                "UDZO",
                str(dmg_path),
            ],
            check=True,
        )
    return dmg_path


def main() -> int:
    if sys.platform != "darwin":
        print(
            "Note: scripts/build_mac.py must be executed on macOS (or GitHub Actions 'macos-latest').\n"
            "On Windows, use 'uv run python scripts/build_exe.py'.",
            file=sys.stderr,
        )
        return 1

    project_root = Path(__file__).resolve().parents[1]
    icon_path = build_icns(project_root / "assets" / "app_icon.icns")
    entry_script = project_root / "main.py"
    dist_dir = project_root / "dist"
    build_dir = project_root / "build"
    version_str = _read_package_version(project_root)

    clean_requested = "--clean" in sys.argv
    app_bundle_path = dist_dir / f"{APP_BUNDLE_NAME}.app"
    if app_bundle_path.exists():
        shutil.rmtree(app_bundle_path)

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
        "--onedir",
        "--windowed",
        "--name",
        APP_BUNDLE_NAME,
        "--icon",
        str(icon_path),
        "--osx-bundle-identifier",
        BUNDLE_IDENTIFIER,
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

    print("Running PyInstaller macOS .app bundle build...")
    result = subprocess.run(cmd, cwd=str(project_root), check=False)
    if result.returncode != 0:
        print(f"PyInstaller failed with exit code {result.returncode}", file=sys.stderr)
        return result.returncode

    if not app_bundle_path.is_dir():
        print(f"ERROR: Expected output {app_bundle_path} was not found.", file=sys.stderr)
        return 1

    _patch_info_plist(app_bundle_path, version_str)
    _adhoc_codesign(app_bundle_path)

    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    dmg_path = dist_dir / f"HuggingFaceGUI-macOS-{arch}.dmg"
    if shutil.which("hdiutil") is not None:
        _build_dmg(app_bundle_path, dmg_path)
        size_mb = dmg_path.stat().st_size / (1024 * 1024)
        print(f"SUCCESS: Built macOS app & DMG: {dmg_path} ({size_mb:.1f} MB)")
    else:
        print(f"SUCCESS: Built macOS app bundle: {app_bundle_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
