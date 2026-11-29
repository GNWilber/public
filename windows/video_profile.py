#!/usr/bin/env python3
"""
windows/video_profile.py - Video encoding profile for Windows 11.
Target hardware: NVIDIA RTX 3060 Ti (Ampere, 7th-gen NVENC).
  - Supports hardware H.265/HEVC encoding (8-bit and 10-bit via hevc_nvenc).
  - Does NOT have hardware AV1 encoding (AV1 decode only).
  - Automatically falls back to CPU libx265 if NVENC is unavailable.
"""

from __future__ import annotations

import subprocess


def _probe_nvenc() -> bool:
    """Verify that hevc_nvenc actually initializes on the current GPU/driver."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=256x256:d=0.1",
        "-frames:v",
        "1",
        "-c:v",
        "hevc_nvenc",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, check=False)
    return res.returncode == 0


def detect_encoder(is_10bit: bool = False) -> dict:
    """Detect best available HEVC encoder on Windows."""
    if _probe_nvenc():
        return {
            "name": "hevc_nvenc",
            "label": "NVIDIA NVENC HEVC (RTX GPU)",
            "device": None,
        }
    return {
        "name": "libx265",
        "label": "CPU x265 (Software fallback - NVENC unavailable)",
        "device": None,
    }


def _nvenc_tier(height: int, fps: float) -> tuple[int, int]:
    """
    Proven RTX 3060 Ti hevc_nvenc quality ladder for visually transparent movie compression.
    Returns (cq, maxrate_mbps).
    """
    high_fps = fps > 35.0
    if height <= 720:
        return (22, 8 if high_fps else 6)
    if height <= 1080:
        return (21, 16 if high_fps else 12)
    if height <= 1440:
        return (20, 32 if high_fps else 22)
    return (19, 65 if high_fps else 50)


def build_optimal_movie_args(
    encoder: dict,
    width: int,
    height: int,
    fps: float,
    is_10bit: bool,
    is_hdr: bool,
    out_ext: str,
) -> tuple[list[str], list[str]]:
    """Build FFmpeg args for visually transparent movie compression."""
    use_10bit = is_10bit or is_hdr

    if encoder["name"] == "hevc_nvenc":
        cq, maxrate = _nvenc_tier(height, fps)
        bufsize = maxrate * 2
        args = [
            "-c:v", "hevc_nvenc",
            "-preset", "p7",
            "-tune", "hq",
            "-rc", "vbr",
            "-cq", str(cq),
            "-b:v", "0",
            "-maxrate", f"{maxrate}M",
            "-bufsize", f"{bufsize}M",
            "-multipass", "fullres",
            "-spatial-aq", "1",
            "-aq-strength", "8",
            "-temporal-aq", "1",
            "-rc-lookahead", "32",
            "-bf", "4",
            "-b_ref_mode", "middle",
        ]
        if use_10bit:
            args += ["-profile:v", "main10", "-pix_fmt", "p010le"]
    else:
        crf = 21 if height <= 720 else (20 if height <= 1080 else 19)
        args = [
            "-c:v", "libx265",
            "-preset", "medium",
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
    """Build FFmpeg args targeting a specific video bitrate (kbps)."""
    maxrate = max(video_bitrate_kbps + 100, int(video_bitrate_kbps * 1.35))
    bufsize = maxrate * 2

    if encoder["name"] == "hevc_nvenc":
        args = [
            "-c:v", "hevc_nvenc",
            "-preset", "p7",
            "-tune", "hq",
            "-rc", "vbr",
            "-b:v", f"{video_bitrate_kbps}k",
            "-maxrate", f"{maxrate}k",
            "-bufsize", f"{bufsize}k",
            "-multipass", "fullres",
            "-spatial-aq", "1",
            "-aq-strength", "8",
            "-temporal-aq", "1",
            "-rc-lookahead", "32",
        ]
        if is_10bit:
            args += ["-profile:v", "main10", "-pix_fmt", "p010le"]
    else:
        args = [
            "-c:v", "libx265",
            "-preset", "medium",
            "-b:v", f"{video_bitrate_kbps}k",
            "-maxrate", f"{maxrate}k",
            "-bufsize", f"{bufsize}k",
        ]
        if is_10bit:
            args += ["-profile:v", "main10", "-pix_fmt", "yuv420p10le"]

    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return ([], args)
