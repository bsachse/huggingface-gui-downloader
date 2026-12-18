# Hugging Face GUI Downloader

[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](https://github.com/bsachse/huggingface-gui-downloader/releases)
[![Portable EXE](https://img.shields.io/badge/Format-Standalone%20Portable%20.EXE-f59e0b)](https://github.com/bsachse/huggingface-gui-downloader/releases)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-10b981.svg)](LICENSE)

A standalone, portable **Windows GUI** (`HFHubDownloader.exe`) to search, browse, and download **Hugging Face models, GGUF quantizations, and datasets**—built for anyone who prefers a clean desktop app over using `huggingface-cli` or `hf` in the terminal.

![Hugging Face GUI Downloader Screenshot](assets/screenshot.png)

<details>
<summary><b>☀ Preview Light Mode</b></summary>
<br>

![Hugging Face GUI Downloader — Light Mode](assets/screenshot-light.png)

</details>

## Why a GUI Instead of the Hugging Face CLI?

Downloading models and datasets with `huggingface-cli` works, but remembering flags (`--local-dir`, `--include`, `--repo-type dataset`, `--revision`), hunting down exact `.gguf` filenames, and managing tokens in the terminal gets tedious fast. **Hugging Face GUI Downloader** wraps the official [`huggingface_hub`](https://github.com/huggingface/huggingface_hub) SDK in a portable desktop interface so you can point, pick exact files, choose any destination folder, and download with pause/resume—zero CLI required.

## Key Features

- **Zero-Install Portable Windows `.exe`:** Copy `HFHubDownloader.exe` to your Desktop, external SSD, or another Windows PC and run it directly. No Python or command-line setup required; portable settings save next to the `.exe` in `hf_downloader_config.json`.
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
  - **Clean Local Folder *(Default)*:** Saves real files directly to `<Save Location>/<Repo Name>/` with zero symlinks—ready immediately for **LM Studio**, **llama.cpp**, **ComfyUI**, **KoboldCpp**, **Ollama**, or local Python scripts.
  - **Hugging Face Hub Cache:** Optional dropdown mode to download into the standard Hugging Face cache layout at any custom folder.
- **Gated & Private Model Support:** Click **🔑 HF Token** in the top bar to paste and verify (`@username`) your Hugging Face Read token for gated repos like Llama, Gemma, or Flux. Choose session-only (in-memory) or remembered config storage.
- **Download Queue with Pause, Resume & Per-File Progress:** Expand any queue item (`▸`) to inspect per-file progress bars, live transfer speed (`MB/s`), ETA, and HTTP byte-range resume across pauses.
- **Built-In Update Checker & Verified Self-Update:** Click **↻ Updates** in the top bar (or let it check quietly on launch) to see new GitHub Releases and upgrade `HFHubDownloader.exe` in-place with automatic SHA-256 checksum verification.
- **Light & Dark Mode Toggle:** Switch instantly between Dark Mode and Light Mode from the top bar (`☀ Light` / `🌙 Dark`), saved automatically in your portable config.

## Quick Start (Portable `.exe`)

1. Download **`HFHubDownloader.exe`** from the [Releases](https://github.com/bsachse/huggingface-gui-downloader/releases) page.
2. Double-click `HFHubDownloader.exe` to launch.
3. Search Hugging Face on the left (or paste any repo ID / URL at the top), check the files you want, pick your **Save Location**, and click **⬇ Download Selected**.

### Downloading Gated Models (Llama, Gemma, Flux, etc.)

1. Click **Open on HF ↗** on the gated repo and accept its license terms on Hugging Face.
2. Create a **Read** token at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) *(if using a fine-grained token, enable "Read access to contents of all public gated repos you can access")*.
3. Click **🔑 HF Token** in the app, paste your token, click **Verify**, and click **Save**.

### Windows SmartScreen Note

Because `HFHubDownloader.exe` is an unsigned open-source binary, Windows Defender SmartScreen may show *"Windows protected your PC"* on first launch. You can click **More info → Run anyway**, verify the published `.sha256` checksum, or compile the `.exe` yourself directly from source in under a minute below.

## Running & Building from Source

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```powershell
# Install dependencies
uv sync

# Run the GUI from source
uv run python main.py

# Run automated tests
uv run pytest -v

# Build standalone portable dist/HFHubDownloader.exe
uv run python scripts/build_exe.py
```

## License

This project's source code is licensed under the [MIT License](LICENSE). Prebuilt binaries bundle [PySide6](https://doc.qt.io/qtforpython-6/) (LGPLv3) and [`huggingface_hub`](https://github.com/huggingface/huggingface_hub) (Apache-2.0).
