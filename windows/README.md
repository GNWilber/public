# Windows 11 Setup (`windows/`)

Configuration, installer, video encoding profile, and standalone desktop utility for the Windows 11 desktop PC.

## Hardware Context

- **GPU**: NVIDIA GeForce RTX 3060 Ti (Ampere, 7th-gen NVENC / 5th-gen NVDEC)
  - **Hardware encoding**: H.265/HEVC (`hevc_nvenc`, 8-bit and 10-bit) and H.264 (`h264_nvenc`).
  - **AV1 note**: RTX 3060 Ti supports **AV1 hardware decoding only** — it does **not** have an AV1 hardware encoder (AV1 NVENC starts with RTX 40-series). Therefore `hevc_nvenc` is used as the primary GPU codec.

## Contents

- `install.ps1` — Checks dependencies and installs the `gntools` PowerShell function (with persistent directory changes) into both PowerShell 7 and Windows PowerShell 5.1 profiles.
- `video_profile.py` — Loaded automatically by `../video_convert.py`. Probes `hevc_nvenc` and uses a resolution/FPS-aware high-quality VBR/CQ ladder (`p7`, `tune hq`, `multipass fullres`, `spatial-aq`, `temporal-aq`, 10-bit/HDR aware). Automatically falls back to CPU `libx265` on machines without NVIDIA NVENC.
- `desktopsorter/` — Standalone native C++ desktop icon sorter for Windows Startup (not included in `gntools`). See [`desktopsorter/README.md`](desktopsorter/README.md).

## Prerequisites

Install required tools using `winget` in PowerShell:

```powershell
winget install Python.Python.3.12
winget install Git.Git
winget install Gyan.FFmpeg
winget install yt-dlp.yt-dlp
```

> **Note about `yt-dlp` updates on Windows**: `ytdlp_download.py` automatically runs `yt-dlp -U` whenever you launch the downloader on Windows, so you don't run into broken outdated extractors.

## Installation

1. Clone the repo into `C:\Users\<YourUser>\Documents\Git\public`:
   ```powershell
   mkdir "$HOME\Documents\Git" -Force
   cd "$HOME\Documents\Git"
   git clone <your-repo-url> public
   ```
2. Allow local PowerShell scripts (one-time, if not already set):
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```
3. Run the installer:
   ```powershell
   & "$HOME\Documents\Git\public\windows\install.ps1"
   ```
4. Reload PowerShell (or run `. $PROFILE`) and type:
   ```powershell
   gntools
   ```

## Optimal Movie Compression Ladder (`video_profile.py`)

When running **Convert Video -> 3. Optimal movie compression** on Windows with `hevc_nvenc`, `video_profile.py` detects resolution, frame rate, bit depth, and HDR automatically and applies:

| Resolution | <= 35 fps | > 35 fps | CQ |
|---|---|---|---|
| <= 720p | maxrate 6M / bufsize 12M | maxrate 8M / bufsize 16M | 22 |
| <= 1080p | maxrate 12M / bufsize 24M | maxrate 16M / bufsize 32M | 21 |
| <= 1440p | maxrate 22M / bufsize 44M | maxrate 32M / bufsize 64M | 20 |
| 4K+ | maxrate 50M / bufsize 100M | maxrate 65M / bufsize 130M | 19 |

All tiers use `-preset p7 -tune hq -rc vbr -b:v 0 -multipass fullres -spatial-aq 1 -aq-strength 8 -temporal-aq 1 -rc-lookahead 32 -bf 4 -b_ref_mode middle`, preserve 10-bit/HDR when present (`main10` + `p010le`), copy all audio tracks untouched, and preserve embedded subtitles when the source is `.mkv`.
