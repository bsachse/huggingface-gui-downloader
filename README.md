# HF Hub Downloader

A standalone, single-file portable Windows desktop GUI (`HFHubDownloader.exe`) for searching, inspecting, and downloading **Models** and **Datasets** from Hugging Face—without needing to work in the CLI.

![HF Hub Downloader GUI](assets/screenshot.png)

## Features

- **Single Portable `.exe`:** Download and run `HFHubDownloader.exe` directly from anywhere (Desktop, external SSD, another Windows PC) with no Python installation required. Settings are stored portably next to the executable in `hf_downloader_config.json`.
- **Live Hugging Face Search:** Browse and search **Models** or **Datasets** with sorting (`Trending`, `Most Downloads`, `Most Likes`, `Recently Updated`) and quick tag filters (`GGUF`, `Safetensors`, `Parquet`, etc.).
- **Smart Paste Input:** Paste any of the following into the top bar:
  - Plain repo IDs (`bartowski/Llama-3.2-1B-Instruct-GGUF`, `datasets/fka/awesome-chatgpt-prompts`)
  - Full `https://huggingface.co/...` browser URLs (including direct `/blob/main/file.gguf` or `/tree/main/subfolder` links)
  - `hf://` URIs
  - Copied `huggingface-cli download ...` or `hf download ...` commands
- **Granular File Picker:**
  - Filter files live by name, quantization, or glob (`Q4_K_M`, `*.gguf`, `*.safetensors`, `data/*`) plus dynamic extension filter chips.
  - Multi-GGUF repos start unchecked so you pick only the quantization(s) you want; standard models pre-select all files for 1-click downloading.
  - Numeric size sorting, right-click actions, and live free disk space checks on the destination drive.
- **Flexible Storage Modes & Custom Save Locations:**
  - **Clean Local Folder *(Default)*:** Saves real files directly into your chosen folder (`<Save Location>/<Repo Name>/`) with zero symlinks—ready for LM Studio, llama.cpp, ComfyUI, KoboldCpp, or local Python scripts.
  - **Hugging Face Hub Cache:** Optional dropdown toggle to download into standard Hugging Face cache format at any custom cache root.
- **Gated & Private Repository Support:** Click **🔑 HF Token** in the top bar to paste and verify (`@username`) a Read token, with optional session-only (in-memory) or persistent portable config storage.
- **Resumable Download Queue:** Expandable queue rows (`▸`) showing overall and per-file progress bars, live speed, ETA, and **Pause / Resume / Cancel** with HTTP byte-range resume across pauses.

## Downloading Gated Models (Llama, Gemma, Flux, etc.)

1. Click **Open on HF ↗** on the gated repo and accept the model's license terms on Hugging Face.
2. Create a **Read** token at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) *(if using a fine-grained token, enable "Read access to contents of all public gated repos you can access")*.
3. Open **🔑 HF Token** in the app, paste your token, click **Verify**, and click **Save**.

## Windows SmartScreen Note

Because `HFHubDownloader.exe` is an unsigned open-source executable, Windows Defender SmartScreen may show *"Windows protected your PC"* the first time you run a downloaded release binary. You can click **More info → Run anyway**, verify the published `.sha256` checksum, or build the `.exe` yourself directly from source in under a minute below.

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
