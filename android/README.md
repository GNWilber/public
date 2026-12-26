# Android / Termux Setup (`android/`)

Configuration, installer, and mobile-tuned video encoding profile for **Samsung Galaxy S25** running **Termux**.

## Storage Path Convention

On Android, internal storage `Documents` lives at `/storage/emulated/0/Documents`, mapped by Termux to **`~/storage/shared/Documents`**. The repository lives at:
```text
~/storage/shared/Documents/Git/public
```

During installation, `android/install.sh` also creates a convenience symlink `~/Documents -> ~/storage/shared/Documents` so `~/Documents/Git/public` works as well.

When launching `gntools` on Android (Termux), it automatically starts in Android's shared `Download` folder (`~/storage/shared/Download`, i.e. `/storage/emulated/0/Download`) instead of Termux's internal home directory.

## Contents

- `install.sh` — Sets up Termux storage permissions, creates the `~/Documents` symlink, offers to install missing Termux packages (`python`, `git`, `ffmpeg`, `yt-dlp`), and registers the `gntools` shell function (with persistent directory changes) in `~/.bashrc` (and `~/.zshrc` if present).
- `video_profile.py` — Loaded automatically by `../video_convert.py`. Uses ARM64 software HEVC (`libx265`) tuned for mobile thermals (`medium` preset up to 1080p, `fast` preset above 1080p), since Termux FFmpeg does not reliably expose Android MediaCodec hardware encoders.

## First-Time Setup in Termux

> **Tip**: Install Termux from **F-Droid** or **GitHub Releases** (the old Play Store version is unmaintained).

1. Grant storage access and install Git:
   ```bash
   termux-setup-storage
   pkg update -y && pkg install -y git
   ```
2. Clone the repository into Android's `Documents/Git/public` folder:
   ```bash
   mkdir -p ~/storage/shared/Documents/Git
   cd ~/storage/shared/Documents/Git
   git clone <your-repo-url> public
   ```
3. Run the Android installer:
   ```bash
   bash ~/storage/shared/Documents/Git/public/android/install.sh
   ```
4. Reload Termux (or run `source ~/.bashrc`) and start `gntools`:
   ```bash
   source ~/.bashrc
   gntools
   ```

## Updating `yt-dlp` on Termux

Whenever YouTube changes its API and downloads fail on Android, update `yt-dlp` with:

```bash
pip install -U yt-dlp
```

## Notes on Mobile Video Conversion

- Encoding 30–40 GB 4K movies is best done on the Windows PC (RTX 3060 Ti `hevc_nvenc`), while Termux is great for quick clips, target-MB compression for messaging apps, and extracting subtitles on the go.
- All `yt-dlp` downloads automatically use `--windows-filenames` so file names stay valid on Android's shared storage filesystem.
