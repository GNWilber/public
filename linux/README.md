# Linux Setup (`linux/`)

Configuration, installer, and auto-detecting video encoding profile for Linux (primarily **Fedora** on an Intel integrated-GPU laptop, compatible with Debian/Ubuntu/Arch).

## Contents

- `install.sh` — Checks dependencies and adds the `gntools` shell function (with persistent directory changes) to `~/.bashrc` (and `~/.zshrc` if zsh is present).
- `video_profile.py` — Loaded automatically by `../video_convert.py`. Tests real hardware encoder initialization in priority order:
  1. **NVIDIA NVENC (`hevc_nvenc`)** — if running on an NVIDIA GPU
  2. **Intel / AMD VA-API (`hevc_vaapi`)** — via `/dev/dri/renderD*` (tested with a 1-frame probe so it never crashes on missing drivers)
  3. **CPU `libx265` fallback** — software HEVC with excellent visual quality per GB

## Fedora Setup (Recommended for Intel iGPU Hardware Acceleration)

Fedora's default `ffmpeg-free` package omits proprietary codecs and hardware HEVC encoding. To get full FFmpeg + Intel QuickSync VA-API hardware encoding on Fedora:

```bash
# 1. Core packages
sudo dnf install -y python3 git yt-dlp

# 2. Enable RPM Fusion Free (for full FFmpeg)
sudo dnf install -y \
  https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm

# 3. Swap ffmpeg-free for full ffmpeg
sudo dnf swap -y ffmpeg-free ffmpeg --allowerasing

# 4. Install Intel VA-API media driver (Broadwell / Gen8+ Intel iGPUs)
sudo dnf install -y intel-media-driver libva-utils
```

Verify Intel VA-API works by checking `vainfo | grep HEVC`. If `VAEntrypointEncSlice` / `VAEntrypointEncSliceLP` appears for HEVC, `video_convert.py` will automatically use `hevc_vaapi`. Otherwise it cleanly falls back to CPU `libx265`.

### Other Distros

- **Debian / Ubuntu**:
  ```bash
  sudo apt update && sudo apt install -y python3 git ffmpeg yt-dlp intel-media-va-driver vainfo
  ```
- **Arch Linux**:
  ```bash
  sudo pacman -S --needed python git ffmpeg yt-dlp intel-media-driver libva-utils
  ```

## Installation

1. Clone the repository into `~/Documents/Git/public`:
   ```bash
   mkdir -p ~/Documents/Git
   cd ~/Documents/Git
   git clone <your-repo-url> public
   ```
2. Run the Linux installer:
   ```bash
   bash ~/Documents/Git/public/linux/install.sh
   ```
3. Reload your shell and launch:
   ```bash
   source ~/.bashrc
   gntools
   ```
