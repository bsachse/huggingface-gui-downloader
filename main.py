"""Standalone entrypoint for HF Hub Downloader GUI."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

# Crucial for PyInstaller --windowed (console=False) builds where stdout/stderr are None:
# tqdm and logging inside dependencies expect valid stream objects.
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

# Ensure src/ is importable when running `python main.py` directly in dev mode
_SRC_DIR = Path(__file__).resolve().parent / "src"
if _SRC_DIR.exists() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from hf_downloader.gui import run_gui_app  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(run_gui_app())
