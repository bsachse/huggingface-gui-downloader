# Hugging Face GUI Downloader

[![Platform: Windows](https://img.shields.io/badge/Windows-10%2F11%20Portable%20.EXE-0078D6?logo=windows&logoColor=white)](https://github.com/bsachse/huggingface-gui-downloader/releases)
[![Platform: macOS](https://img.shields.io/badge/macOS-Apple%20Silicon%20.DMG-111827?logo=apple&logoColor=white)](https://github.com/bsachse/huggingface-gui-downloader/releases)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-10b981.svg)](LICENSE)

A standalone, cross-platform **desktop GUI for Windows and macOS** to search, browse, and download **Hugging Face models, GGUF quantizations, and datasets**—built for anyone who prefers a clean desktop app over using `huggingface-cli` or `hf` in the terminal.

![Hugging Face GUI Downloader Screenshot](assets/screenshot.png)

<details>
<summary><b>☀ Preview Light Mode</b></summary>
<br>

![Hugging Face GUI Downloader — Light Mode](assets/screenshot-light.png)

</details>

## Why a GUI Instead of the Hugging Face CLI?

Downloading models and datasets with `huggingface-cli` works, but remembering flags (`--local-dir`, `--include`, `--repo-type dataset`, `--revision`), hunting down exact `.gguf` filenames, and managing tokens in the terminal gets tedious fast. **Hugging Face GUI Downloader** wraps the official [`huggingface_hub`](https://github.com/huggingface/huggingface_hub) SDK in a native desktop interface so you can point, pick exact files, choose any destination folder, and download with pause/resume—zero CLI required.

## Key Features

- **Native Windows & macOS Releases:**
  - **Windows:** Single-file portable `HFHubDownloader.exe`—copy anywhere (Desktop, external SSD, another PC) and run with no Python install. Settings save portably next to the `.exe` in `hf_downloader_config.json`.
  - **macOS (Apple Silicon):** Native `HuggingFaceGUI.app` packaged inside `HuggingFaceGUI-macOS-arm64.dmg` (settings save cleanly in `~/Library/Application Support/HFHubDownloader/`).
- **Built-In Hugging Face Search (Models & Datasets):** Search Hugging Face live, sort by `Trending`, `Most Downloads`, `Most Likes`, or `Recently Updated`, and filter by tags (`GGUF`, `Safetensors`, `Parquet`, `Text Generation`, etc.).
- **Smart Paste Bar:** Paste almost anything directly from your browser or model card:
  - Plain repo IDs (`bartowski/Llama-3.2-1B-Instruct-GGUF`, `datasets/fka/awesome-chatgpt-prompts`)
  - Full `https://huggingface.co/...` URLs (including direct `/blob/main/file.gguf` or `/tree/main/subfolder` links)
  - `hf://` URIs
  - Even copied `huggingface-cli download ...` or `hf download ...` snippets
- **Selective File Picker (Great for GGUF Quantizations):**
  - Filter files live by name, quantization, or glob (`Q4_K_M`, `*.gguf`, `*.safetensors`, `data/*`) plus one-click extension filter chips.
  - Multi-GGUF repos start unchecked so you don't accidentally queue 50 GB of extra quantizations; standard models pre-select all files for one-click download.
  - Sort numerically by file size and see real-time free disk space on your destination drive before starting.
- **Clean Local Folders (No Symlinks) or HF Cache Mode:**
  - **Clean Local Folder *(Default)*:** Saves real files directly to `<Save Location>/<Repo Name>/` with zero symlinks—ready immediately for **LM Studio**, **llama.cpp**, **ComfyUI**, **KoboldCpp**, **Ollama**, **MLX**, or local Python scripts.
  - **Hugging Face Hub Cache:** Optional dropdown mode to download into the standard Hugging Face cache layout at any custom folder.
- **Gated & Private Model Support:** Click **🔑 HF Token** in the top bar to paste and verify (`@username`) your Hugging Face Read token for gated repos like Llama, Gemma, or Flux. Choose session-only (in-memory) or remembered config storage.
- **Download Queue with Pause, Resume & Per-File Progress:** Expand any queue item (`▸`) to inspect per-file progress bars, live transfer speed (`MB/s`), ETA, and HTTP byte-range resume across pauses.
- **Built-In Update Checker & Verified Self-Update:** Click **↻ Updates** in the top bar (or let it check quietly on launch) to check GitHub Releases—upgrading `HFHubDownloader.exe` in-place on Windows or downloading a SHA-256-verified `.dmg` on macOS.
- **Light & Dark Mode Toggle:** Switch instantly between Dark Mode and Light Mode from the top bar (`☀ Light` / `🌙 Dark`).

## Quick Start

### Windows (Portable `.exe`)
1. Download **`HFHubDownloader.exe`** from the [Releases](https://github.com/bsachse/huggingface-gui-downloader/releases) page.
2. Double-click `HFHubDownloader.exe` to launch.

### macOS (Apple Silicon `.dmg`)
1. Download **`HuggingFaceGUI-macOS-arm64.dmg`** from the [Releases](https://github.com/bsachse/huggingface-gui-downloader/releases) page.
2. Open the `.dmg`, drag **`HuggingFaceGUI.app`** into **`Applications`**, and launch it.

### Downloading Gated Models (Llama, Gemma, Flux, etc.)
1. Click **Open on HF ↗** on the gated repo and accept its license terms on Hugging Face.
2. Create a **Read** token at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) *(if using a fine-grained token, enable "Read access to contents of all public gated repos you can access")*.
3. Click **🔑 HF Token** in the app, paste your token, click **Verify**, and click **Save**.

### OS Security Prompts for Unsigned Open-Source Builds
- **Windows SmartScreen:** On first launch of a downloaded `.exe`, Windows Defender SmartScreen may display *"Windows protected your PC"*. Click **More info → Run anyway** (you can also verify the `.sha256` checksum or build from source below).
- **macOS Gatekeeper:** Because the `.app` is ad-hoc signed rather than notarized with a paid Apple Developer ID, macOS may block first launch from Downloads/Applications. Go to **System Settings → Privacy & Security → scroll down and click Open Anyway** (or run `xattr -cr /Applications/HuggingFaceGUI.app` once).

## Running & Building from Source

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```bash
# Install dependencies
uv sync

# Run the GUI from source (Windows, macOS, or Linux)
uv run python main.py

# Run automated tests
uv run pytest -v

# Build standalone Windows portable executable (dist/HFHubDownloader.exe)
uv run python scripts/build_exe.py

# Build macOS .app bundle and disk image (dist/HuggingFaceGUI-macOS-arm64.dmg)
uv run python scripts/build_mac.py
```

## License

This project's source code is licensed under the [MIT License](LICENSE). Prebuilt binaries bundle [PySide6](https://doc.qt.io/qtforpython-6/) (LGPLv3) and [`huggingface_hub`](https://github.com/huggingface/huggingface_hub) (Apache-2.0).
