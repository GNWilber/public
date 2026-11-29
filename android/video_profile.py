#!/usr/bin/env python3
"""
android/video_profile.py - Video encoding profile for Android (Termux on Galaxy S25).
Termux FFmpeg does not reliably expose Android MediaCodec hardware encoders, so
software HEVC (libx265) on ARM64 is used for high quality and full compatibility.
Presets are tuned to balance visual quality and mobile thermals.
"""


from __future__ import annotations


def detect_encoder(is_10bit: bool = False) -> dict:
    """Return CPU x265 encoder profile for Termux."""
    return {
        "name": "libx265",
        "label": "CPU x265 (Termux ARM64)",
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
) -> tuple[list[str], list[str]]:
    """Build FFmpeg args for high-quality movie compression on Android/Termux."""
    use_10bit = is_10bit or is_hdr
    crf = 22 if height <= 720 else (21 if height <= 1080 else 20)
    # Use 'fast' above 1080p to keep phone thermals and battery usage reasonable
    preset = "medium" if height <= 1080 else "fast"

    args = [
        "-c:v", "libx265",
        "-preset", preset,
        "-crf", str(crf),
        "-x265-params", "aq-mode=3",
    ]
    if use_10bit:
        args += ["-profile:v", "main10", "-pix_fmt", "yuv420p10le"]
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
        "-b:v", f"{video_bitrate_kbps}k",
        "-maxrate", f"{maxrate}k",
        "-bufsize", f"{bufsize}k",
    ]
    if is_10bit:
        args += ["-profile:v", "main10", "-pix_fmt", "yuv420p10le"]
    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return ([], args)
