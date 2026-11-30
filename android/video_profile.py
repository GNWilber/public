#!/usr/bin/env python3
"""
android/video_profile.py - Video encoding profile for Android (Termux on Galaxy S25).
Termux FFmpeg uses ARM64 CPU encoding (libx265). Presets are tuned to keep
encoding speed and mobile thermals practical.
"""

from __future__ import annotations


def detect_encoder(is_10bit: bool = False) -> dict:
    """Return CPU x265 encoder profile for Termux."""
    return {
        "name": "libx265",
        "label": "CPU x265 10-bit (Termux ARM64)",
        "is_hw": False,
        "device": None,
    }


def build_optimal_movie_args(
    encoder: dict,
    width: int,
    height: int,
    fps: float,
    is_10bit: bool,
    is_hdr: bool,
    out_ext: str,
    quality_mode: str = "fast",
    src_codec: str = "",
) -> tuple[list[str], list[str]]:
    """
    Build FFmpeg args for compression on Android/Termux.
    quality_mode:
      - 'fast':    x265 fast (practical speed & thermals on phone)
      - 'quality': x265 medium (better compression for short clips)
    """
    if quality_mode in ("quality", "cpu"):
        crf = 21 if height <= 1080 else 20
        preset = "medium"
    else:
        crf = 23 if height <= 720 else (22 if height <= 1080 else 21)
        preset = "fast"

    args = [
        "-c:v", "libx265",
        "-preset", preset,
        "-crf", str(crf),
        "-profile:v", "main10",
        "-pix_fmt", "yuv420p10le",
        "-x265-params", "aq-mode=3",
    ]
    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return ([], args)


def build_target_size_args(
    encoder: dict,
    video_bitrate_kbps: int,
    is_10bit: bool,
    out_ext: str,
    quality_mode: str = "fast",
    src_codec: str = "",
) -> tuple[list[str], list[str]]:
    """Build FFmpeg args targeting a specific video bitrate (kbps) on Android/Termux."""
    maxrate = max(video_bitrate_kbps + 100, int(video_bitrate_kbps * 1.4))
    bufsize = maxrate * 2
    preset = "medium" if quality_mode in ("quality", "cpu") else "fast"

    args = [
        "-c:v", "libx265",
        "-preset", preset,
        "-profile:v", "main10",
        "-pix_fmt", "yuv420p10le",
        "-b:v", f"{video_bitrate_kbps}k",
        "-maxrate", f"{maxrate}k",
        "-bufsize", f"{bufsize}k",
    ]
    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return ([], args)
