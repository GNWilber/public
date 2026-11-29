#!/usr/bin/env python3
"""
android/video_profile.py - Video encoding profile for Android (Termux on Galaxy S25).
Termux FFmpeg does not reliably expose Android MediaCodec hardware encoders, so
software 10-bit HEVC (libx265 Main10) on ARM64 is used for high quality and full
compatibility.
"""

from __future__ import annotations


def detect_encoder(is_10bit: bool = False) -> dict:
    """Return CPU x265 10-bit encoder profile for Termux."""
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
) -> tuple[list[str], list[str]]:
    """
    Build FFmpeg args for high-quality compression on Android/Termux.
    quality_mode:
      - 'fast': Balanced speed/thermals (medium <=1080p, fast >1080p)
      - 'best': Maximum compression (slow preset, ideal for shorter clips)
    """
    if quality_mode == "best":
        crf = 20 if height <= 1080 else 19
        preset = "slow"
    else:
        crf = 22 if height <= 720 else (21 if height <= 1080 else 20)
        preset = "medium" if height <= 1080 else "fast"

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
) -> tuple[list[str], list[str]]:
    """Build FFmpeg args targeting a specific video bitrate (kbps) on Android/Termux."""
    maxrate = max(video_bitrate_kbps + 100, int(video_bitrate_kbps * 1.4))
    bufsize = maxrate * 2

    args = [
        "-c:v", "libx265",
        "-preset", "fast",
        "-profile:v", "main10",
        "-pix_fmt", "yuv420p10le",
        "-b:v", f"{video_bitrate_kbps}k",
        "-maxrate", f"{maxrate}k",
        "-bufsize", f"{bufsize}k",
    ]
    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return ([], args)
