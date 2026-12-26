# gntools (`~/Documents/Git/public`)

Personal cross-platform CLI utility suite built for three daily devices:

1. **Windows 11 PC** — Desktop with NVIDIA RTX 3060 Ti (`windows/`)
2. **Linux Laptop** — Intel integrated GPU, usually Fedora (`linux/`)
3. **Android Phone** — Samsung Galaxy S25 running Termux (`android/`)

This repository always lives at **`~/Documents/Git/public`** on Windows/Linux and **`~/storage/shared/Documents/Git/public`** on Android Termux (with a `~/Documents` symlink created by the installer).

---

## Architecture & Context

Cross-platform tools live in the **repository root** and use only the Python 3 standard library (no third-party `pip` packages required for the scripts themselves). OS-specific installers, hardware video encoding profiles, and Windows-only utilities live in their respective platform folders.

```text
public/
├── README.md                 # Main overview & architecture context
├── .gitattributes            # Enforces LF for .sh/.py and CRLF for .ps1
├── gntools.py                # Interactive CLI launcher & directory navigator
├── ytdlp_download.py         # Video downloader (yt-dlp, auto-updates on Windows)
├── video_convert.py          # Video converter (loads <os>/video_profile.py)
├── code_export.py            # Exports text files -> code_export.md
├── git_helper.py             # Beginner-friendly interactive Git menu
│
├── windows/
│   ├── README.md             # Windows 11 setup & RTX 3060 Ti notes
│   ├── install.ps1           # PowerShell profile setup for `gntools`
│   ├── video_profile.py      # NVIDIA hevc_nvenc profile (with CPU fallback)
│   └── desktopsorter/        # Standalone C++ Windows desktop icon sorter (NOT in gntools)
│       ├── README.md
│       ├── desktopsorter.cpp
│       └── desktopsorter.exe
│
├── linux/
│   ├── README.md             # Linux / Fedora setup & VA-API notes
│   ├── install.sh            # Bash/Zsh profile setup for `gntools`
│   └── video_profile.py      # Auto-detect: NVENC -> Intel/AMD VA-API -> CPU libx265
│
└── android/
    ├── README.md             # Galaxy S25 + Termux setup & storage notes
    ├── install.sh            # Termux setup, ~/Documents symlink & `gntools`
    └── video_profile.py      # ARM64 CPU libx265 profile tuned for mobile
```

---

## Quick Start

Clone this repository into `~/Documents/Git/public`, then run your platform's installer:

- **Windows 11 (PowerShell)**: see [`windows/README.md`](windows/README.md)
  ```powershell
  powershell -ExecutionPolicy Bypass -File "$HOME\Documents\Git\public\windows\install.ps1"
  ```
- **Linux (Fedora / Debian / Arch)**: see [`linux/README.md`](linux/README.md)
  ```bash
  bash ~/Documents/Git/public/linux/install.sh
  ```
- **Android (Termux)**: see [`android/README.md`](android/README.md)
  ```bash
  bash ~/storage/shared/Documents/Git/public/android/install.sh
  ```

After reloading your shell, run `gntools` from any directory.

---

## Using `gntools`

Running `gntools` opens an interactive numbered menu operating in your current directory on Windows and Linux. On Android (Termux), it automatically starts in Android's shared `Download` folder (`~/storage/shared/Download`, i.e. `/storage/emulated/0/Download`).
When you navigate to another folder inside `gntools`, your terminal **stays in that new directory** after exiting `gntools` (implemented via a lightweight shell wrapper function and `--cwd-file`).

### Menu Options

| # | Tool | Description |
|---|---|---|
| **1** | **Shortcuts** | Quick jump to `Documents`, `Downloads`, `Documents/Git`, `Documents/Git/public`, `Desktop` / `Internal Storage`, `Home`. |
| **2** | **Enter subfolder** | Lists subdirectories of the current folder (with optional toggle for hidden folders) and enters the chosen one. |
| **3** | **Go up (`cd ..`)** | Moves one level up to the parent directory. |
| **4** | **Download Video (`yt-dlp`)** | Prompts for a video URL, fetches available resolutions (480p, 720p, 1080p, 4K, audio-only, etc.), optionally downloads a specific time segment (`start-end`, e.g. `0:30-2:15`), and saves into the current folder using MP4 when possible and filesystem-safe title filenames. Automatically updates `yt-dlp` on Windows. |
| **5** | **Video Tools (`ffmpeg`)** | Lists video files in the current folder and offers: (1) Compress to target size (MB), (2) Compress to optimal size (GPU/CPU profile for large movies), (3) Lossless trim/cut by timestamps (`-c copy` with inclusive keyframe snapping: backward for start, forward for end, clamped to video bounds), (4) Export embedded subtitles (when present), (5) Convert/remux to MP4. When compressing or trimming non-MP4 files, asks whether to output as MP4. |
| **6** | **Export Code (`code_export.py`)** | Automatically detects all plain-text files (skipping binaries and `.git`/`node_modules`/venv folders), asks whether to scan current folder only or recursively, and writes `code_export.md` sorted alphabetically with root files first, then subfolders alphabetically at every level. |
| **7** | **Git Helper (`git_helper.py`)** | Terminal Git menu tailored for GitHub GUI users, ordered from daily actions (`status`, `quick save & push`, `pull`, `commit`, `push`, `diff`, `log`) to branches, clone, stash, undo, and remote setup. |

Every root Python script can also be executed standalone (e.g., `python code_export.py`).

---

## Design Conventions (for Contributors & AI Context)

- **Language**: All code, menus, terminal output, comments, and documentation are in **English**.
- **Zero Python dependencies**: All `.py` files rely exclusively on Python 3's standard library.
- **External CLI tools**: `git`, `ffmpeg` + `ffprobe`, and `yt-dlp`.
- **Platform detection**: `gntools.py` and `video_convert.py` detect `windows`, `android` (via `TERMUX_VERSION` / `PREFIX`), or `linux` at runtime and dynamically load `<platform>/video_profile.py`.
- **Windows Desktop Sorter**: Intentionally kept in C++ under `windows/desktopsorter/` as a standalone autostart executable and intentionally excluded from `gntools`.
