#!/usr/bin/env python3
"""
windows/video_profile.py - Video encoding profile for Windows 11.
Target hardware: NVIDIA RTX 3060 Ti (Ampere, 7th-gen NVENC / 5th-gen NVDEC).
  - Supports hardware H.265/HEVC encoding (8-bit and 10-bit Main10 via hevc_nvenc).
  - Supports zero-copy CUDA hardware decoding (-hwaccel cuda -hwaccel_output_format cuda)
    for H.264 (8-bit), HEVC, VP9, AV1, MPEG-2, and VC-1.
  - Keeps native source bit depth on GPU for ~3x higher throughput (8-bit -> nv12,
    10-bit/HDR -> Main10 p010le natively in VRAM).
  - Automatically falls back to CPU libx265 if NVENC is unavailable.
"""

from __future__ import annotations

import subprocess

NVDEC_8BIT_CODECS = {"h264", "hevc", "vp9", "av1", "mpeg2video", "vc1"}
NVDEC_10BIT_CODECS = {"hevc", "vp9", "av1"}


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


def _can_cuda_hwaccel(src_codec: str, is_10bit: bool) -> bool:
    codec = (src_codec or "").lower()
    if is_10bit:
        return codec in NVDEC_10BIT_CODECS
    return codec in NVDEC_8BIT_CODECS


def detect_encoder(is_10bit: bool = False) -> dict:
    """Detect best available HEVC encoder on Windows."""
    if _probe_nvenc():
        return {
            "name": "hevc_nvenc",
            "label": "NVIDIA NVENC HEVC (RTX GPU)",
            "is_hw": True,
            "device": None,
        }
    return {
        "name": "libx265",
        "label": "CPU x265 (Software fallback - NVENC unavailable)",
        "is_hw": False,
        "device": None,
    }


def _nvenc_optimal_cq(height: int, quality_mode: str) -> int:
    """
    Balanced visually transparent CQ values for Ampere hevc_nvenc.
    Avoids bitrate bloat while remaining transparent on TVs/projectors.
    """
    if quality_mode == "quality":
        if height <= 720:
            return 24
        if height <= 1080:
            return 23
        return 22
    # fast mode
    if height <= 720:
        return 25
    if height <= 1080:
        return 24
    return 23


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
    Build FFmpeg args for visually transparent movie compression.
    quality_mode:
      - 'fast':    Hardware NVENC p4 + CUDA zero-copy decode (fastest)
      - 'quality': Hardware NVENC p5 + multipass qres + CUDA decode (higher efficiency)
      - 'cpu':     Software CPU libx265 10-bit (best compression ratio, for short clips)
    """
    use_10bit = is_10bit or is_hdr
    use_cpu = quality_mode == "cpu" or encoder["name"] != "hevc_nvenc"
    prefix: list[str] = []

    if not use_cpu:
        use_cuda_pipe = _can_cuda_hwaccel(src_codec, is_10bit)
        if use_cuda_pipe:
            prefix = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]

        cq = _nvenc_optimal_cq(height, quality_mode)
        if quality_mode == "quality":
            args = [
                "-c:v", "hevc_nvenc",
                "-preset", "p5",
                "-tune", "hq",
                "-rc", "vbr",
                "-cq", str(cq),
                "-b:v", "0",
                "-multipass", "qres",
                "-spatial-aq", "1",
                "-aq-strength", "6",
                "-rc-lookahead", "20",
                "-bf", "3",
                "-b_ref_mode", "middle",
            ]
        else:
            args = [
                "-c:v", "hevc_nvenc",
                "-preset", "p4",
                "-tune", "hq",
                "-rc", "vbr",
                "-cq", str(cq),
                "-b:v", "0",
                "-spatial-aq", "1",
                "-rc-lookahead", "16",
                "-bf", "3",
            ]

        if use_10bit:
            args += ["-profile:v", "main10"]
            if not use_cuda_pipe:
                args += ["-pix_fmt", "p010le"]
    else:
        crf = 21 if height <= 1080 else 20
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

    return (prefix, args)


def build_target_size_args(
    encoder: dict,
    video_bitrate_kbps: int,
    is_10bit: bool,
    out_ext: str,
    quality_mode: str = "fast",
    src_codec: str = "",
) -> tuple[list[str], list[str]]:
    """Build FFmpeg args targeting a specific video bitrate (kbps)."""
    maxrate = max(video_bitrate_kbps + 100, int(video_bitrate_kbps * 1.35))
    bufsize = maxrate * 2
    use_cpu = quality_mode == "cpu" or encoder["name"] != "hevc_nvenc"
    prefix: list[str] = []

    if not use_cpu:
        use_cuda_pipe = _can_cuda_hwaccel(src_codec, is_10bit)
        if use_cuda_pipe:
            prefix = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]

        if quality_mode == "quality":
            args = [
                "-c:v", "hevc_nvenc",
                "-preset", "p5",
                "-tune", "hq",
                "-rc", "vbr",
                "-b:v", f"{video_bitrate_kbps}k",
                "-maxrate", f"{maxrate}k",
                "-bufsize", f"{bufsize}k",
                "-multipass", "qres",
                "-spatial-aq", "1",
                "-rc-lookahead", "20",
                "-bf", "3",
            ]
        else:
            args = [
                "-c:v", "hevc_nvenc",
                "-preset", "p4",
                "-tune", "hq",
                "-rc", "vbr",
                "-b:v", f"{video_bitrate_kbps}k",
                "-maxrate", f"{maxrate}k",
                "-bufsize", f"{bufsize}k",
                "-spatial-aq", "1",
                "-rc-lookahead", "16",
            ]

        if is_10bit:
            args += ["-profile:v", "main10"]
            if not use_cuda_pipe:
                args += ["-pix_fmt", "p010le"]
    else:
        preset = "medium" if quality_mode == "quality" else "fast"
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

    return (prefix, args)
