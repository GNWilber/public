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

## Encoding Modes (`video_profile.py`)

Both **Target Size (MB)** and **Optimal Movie Compression** let you choose the speed/efficiency mode:

1. **Fast GPU (`hevc_nvenc` `p4` + `-hwaccel cuda` zero-copy pipeline)** — ~3x faster than `p7 + multipass fullres`, keeps native bit depth on GPU (`nv12` for 8-bit, `main10 p010le` for 10-bit/HDR). Best default for full movies.
2. **Quality GPU (`hevc_nvenc` `p5` + `multipass qres` + `-hwaccel cuda`)** — slightly higher compression efficiency while staying fast on RTX 3060 Ti.
3. **Best Size CPU (`libx265` 10-bit Main10, `medium` <=1080p / `fast` >1080p)** — smallest output size and best film-grain preservation; intended for shorter clips when speed doesn't matter.

### Optimal Movie CQ Values (`hevc_nvenc`)

Both `Fast GPU` (`p4`) and `Quality GPU` (`p5` + `multipass qres`) target the **same visual quality** — `Fast GPU` finishes quicker with a slightly larger file, while `Quality GPU` produces a smaller file (and better quality inside a fixed Target MB cap):

| Resolution | CQ (`Fast` & `Quality`) |
|---|---|
| <= 720p | CQ 24 |
| <= 1080p | CQ 23 |
| 1440p / 4K+ | CQ 22 |

All audio tracks are copied untouched (`-c:a copy`), and `.mkv` files preserve all embedded subtitles and chapters.
