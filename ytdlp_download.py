#!/usr/bin/env python3
"""
ytdlp_download.py - Interactive video downloader powered by yt-dlp.
- Automatically updates yt-dlp on Windows before downloading.
- Fetches available resolutions and lets the user pick quality.
- Prefers MP4 output with filesystem-safe titles.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TIMESTAMP_RE = re.compile(r"^\d+(?::\d{1,2}){0,2}(?:\.\d+)?$")


def parse_timestamp_seconds(ts: str) -> float | None:
    """Convert 'SS', 'MM:SS', or 'HH:MM:SS' (with optional decimals) into seconds."""
    if not TIMESTAMP_RE.match(ts):
        return None
    parts = ts.split(":")
    try:
        total = 0.0
        for part in parts:
            total = total * 60.0 + float(part)
        return total
    except ValueError:
        return None


def prompt_time_segment(has_ffmpeg: bool) -> tuple[str | None, str]:
    """
    Optionally ask the user for a time range to download.
    Returns (section_spec, filename_tag).
    Example section_spec: '*0:30-2:15' or '*1:05:00-inf'.
    """
    if not has_ffmpeg:
        return (None, "")

    print("\nTime segment (Enter = full video):")
    print(" Ex: 0:30-2:15 | 0:30- | -2:00")

    while True:
        raw = input("Segment [full]: ").strip()
        if not raw:
            return (None, "")

        if "-" not in raw:
            print("Invalid range. Use a dash between start and end, e.g. 0:30-2:15.")
            continue

        start_raw, end_raw = (part.strip() for part in raw.split("-", 1))
        start_ts = start_raw if start_raw else "0:00"
        end_is_inf = end_raw.lower() in ("", "end", "inf")
        end_ts = "inf" if end_is_inf else end_raw

        start_sec = parse_timestamp_seconds(start_ts)
        if start_sec is None:
            print(f"Invalid start time '{start_ts}'. Use SS, MM:SS, or HH:MM:SS.")
            continue

        if not end_is_inf:
            end_sec = parse_timestamp_seconds(end_ts)
            if end_sec is None:
                print(f"Invalid end time '{end_ts}'. Use SS, MM:SS, or HH:MM:SS.")
                continue
            if end_sec <= start_sec:
                print("End time must be greater than start time.")
                continue

        safe_start = start_ts.replace(":", "-")
        safe_end = "end" if end_is_inf else end_ts.replace(":", "-")
        tag = f" [{safe_start}_{safe_end}]"
        return (f"*{start_ts}-{end_ts}", tag)


def format_duration(seconds: float | int | None) -> str:
    if not seconds:
        return "unknown"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def update_ytdlp_windows() -> None:
    """Update yt-dlp on Windows since it does not auto-update via a system package manager."""
    print("Checking for yt-dlp updates (Windows)...")
    result = subprocess.run(["yt-dlp", "-U"], check=False)
    if result.returncode != 0:
        print("Notice: Automatic self-update did not complete.")
        print("If installed via winget, you can also run: winget upgrade yt-dlp.yt-dlp")


def fetch_video_info(url: str) -> dict | None:
    """Fetch video metadata JSON via yt-dlp without downloading."""
    cmd = [
        "yt-dlp",
        "-J",
        "--no-playlist",
        "--no-warnings",
        url,
    ]
    print("Fetching available formats...")
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0 or not result.stdout:
        err = (result.stderr or result.stdout or "").strip()
        if err:
            print(f"yt-dlp error:\n{err}")
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def extract_resolutions(info: dict) -> list[tuple[int, int]]:
    """Return sorted list of (height, max_fps) pairs from yt-dlp format list."""
    res_fps: dict[int, int] = {}
    for fmt in info.get("formats") or []:
        vcodec = fmt.get("vcodec")
        height = fmt.get("height")
        if not height or vcodec in (None, "none"):
            continue
        fps = int(round(fmt.get("fps") or 0))
        if height not in res_fps or fps > res_fps[height]:
            res_fps[height] = fps

    # Keep standard/useful heights, sorted highest first
    return sorted(res_fps.items(), key=lambda item: item[0], reverse=True)


def resolution_label(height: int, fps: int) -> str:
    tags = {
        2160: "2160p (4K)",
        1440: "1440p (2K)",
        1080: "1080p (Full HD)",
        720: "720p (HD)",
    }
    base = tags.get(height, f"{height}p")
    if fps >= 48:
        return f"{base} {fps}fps"
    return base


def main() -> None:
    print("\n--- Video Downloader (yt-dlp) ---")
    if not shutil.which("yt-dlp"):
        print("Error: 'yt-dlp' is not installed or not in PATH.")
        print("Check the README for your OS to see installation instructions.")
        return

    if sys.platform == "win32":
        update_ytdlp_windows()

    url = input("\nEnter video URL (or press Enter to cancel): ").strip()
    if not url:
        return

    info = fetch_video_info(url)
    has_ffmpeg = shutil.which("ffmpeg") is not None

    options: list[tuple[str, str, int | None]] = []
    # Tuple format: (label, mode, height)

    if info:
        title = info.get("title") or "Unknown title"
        duration = format_duration(info.get("duration"))
        uploader = info.get("uploader") or info.get("channel") or ""
        print(f"\nTitle:    {title}")
        if uploader:
            print(f"Channel:  {uploader}")
        print(f"Duration: {duration}")

        resolutions = extract_resolutions(info)
        options.append(("Best available quality (MP4 preferred)", "best", None))
        for height, fps in resolutions:
            options.append((resolution_label(height, fps), "height", height))
        options.append(("Audio only (MP3)" if has_ffmpeg else "Audio only (best audio)", "audio", None))
    else:
        print("\nCould not fetch detailed format list. Falling back to standard options.")
        options = [
            ("Best available quality (MP4 preferred)", "best", None),
            ("1080p max", "height", 1080),
            ("720p max", "height", 720),
            ("480p max", "height", 480),
            ("Audio only (MP3)" if has_ffmpeg else "Audio only (best audio)", "audio", None),
        ]

    print("\nAvailable quality options:")
    for idx, (label, _, _) in enumerate(options, start=1):
        print(f"  {idx}. {label}")
    print("  0. Cancel")

    choice = input("\nSelect quality: ").strip()
    if choice in ("", "0"):
        return
    if not choice.isdigit():
        print("Invalid choice.")
        return

    idx = int(choice)
    if not (1 <= idx <= len(options)):
        print("Invalid choice.")
        return

    _, mode, height = options[idx - 1]
    section_spec, segment_tag = prompt_time_segment(has_ffmpeg)

    if segment_tag:
        output_template = f"%(title).150B{segment_tag}.%(ext)s"
    else:
        output_template = "%(title).180B.%(ext)s"

    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--windows-filenames",
        "-o",
        output_template,
    ]

    if section_spec:
        cmd += ["--download-sections", section_spec, "--force-keyframes-at-cuts"]

    if mode == "audio":
        if has_ffmpeg:
            cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
        else:
            cmd += ["-f", "bestaudio/best"]
    elif mode == "best":
        cmd += ["-f", "bestvideo+bestaudio/best", "-S", "ext:mp4:m4a"]
        if has_ffmpeg:
            cmd += ["--merge-output-format", "mp4"]
    elif mode == "height" and height is not None:
        cmd += [
            "-f",
            f"bestvideo[height<={height}]+bestaudio/best[height<={height}]/best",
            "-S",
            f"res:{height},ext:mp4:m4a",
        ]
        if has_ffmpeg:
            cmd += ["--merge-output-format", "mp4"]

    cmd.append(url)

    print(f"\nDownloading into: {Path.cwd()}")
    result = subprocess.run(cmd, check=False)
    if result.returncode == 0:
        print("\nDownload completed successfully!")
    else:
        print(f"\nDownload finished with exit code {result.returncode}.")


if __name__ == "__main__":
    main()
