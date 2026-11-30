#!/usr/bin/env python3
"""
linux/video_profile.py - Video encoding profile for Linux (Fedora and other distros).
Automatically detects available hardware acceleration in priority order:
  1. NVIDIA NVENC (hevc_nvenc + CUDA hwaccel)
  2. Intel / AMD VA-API (hevc_vaapi via /dev/dri/renderD*)
  3. CPU libx265 10-bit fallback (software)
"""

from __future__ import annotations

import glob
import subprocess

NVDEC_8BIT_CODECS = {"h264", "hevc", "vp9", "av1", "mpeg2video", "vc1"}
NVDEC_10BIT_CODECS = {"hevc", "vp9", "av1"}


def _probe_nvenc() -> bool:
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
        "-frames:v", "1", "-c:v", "hevc_nvenc", "-f", "null", "-",
    ]
    return subprocess.run(cmd, capture_output=True, check=False).returncode == 0


def _probe_vaapi(device: str, use_10bit: bool = False) -> bool:
    pix = "p010" if use_10bit else "nv12"
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-vaapi_device", device,
        "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
        "-frames:v", "1",
        "-vf", f"format={pix},hwupload",
        "-c:v", "hevc_vaapi",
        "-f", "null", "-",
    ]
    return subprocess.run(cmd, capture_output=True, check=False).returncode == 0


def _can_cuda_hwaccel(src_codec: str, is_10bit: bool) -> bool:
    codec = (src_codec or "").lower()
    if is_10bit:
        return codec in NVDEC_10BIT_CODECS
    return codec in NVDEC_8BIT_CODECS


def detect_encoder(is_10bit: bool = False) -> dict:
    """Auto-detect NVENC -> VA-API (Intel/AMD iGPU) -> CPU libx265."""
    if _probe_nvenc():
        return {
            "name": "hevc_nvenc",
            "label": "NVIDIA NVENC HEVC (Hardware)",
            "is_hw": True,
            "device": None,
            "vaapi_10bit": False,
        }

    render_nodes = sorted(glob.glob("/dev/dri/renderD*"))
    for node in render_nodes:
        if _probe_vaapi(node, use_10bit=True):
            return {
                "name": "hevc_vaapi",
                "label": f"Intel/AMD VA-API HEVC ({node})",
                "is_hw": True,
                "device": node,
                "vaapi_10bit": True,
            }
        if _probe_vaapi(node, use_10bit=False):
            return {
                "name": "hevc_vaapi",
                "label": f"Intel/AMD VA-API HEVC 8-bit ({node})",
                "is_hw": True,
                "device": node,
                "vaapi_10bit": False,
            }

    return {
        "name": "libx265",
        "label": "CPU x265 (Software - no working GPU HEVC encoder detected)",
        "is_hw": False,
        "device": None,
        "vaapi_10bit": False,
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
    """Build FFmpeg args for visually transparent movie compression on Linux."""
    use_10bit = is_10bit or is_hdr
    prefix: list[str] = []

    if quality_mode == "cpu" or encoder["name"] == "libx265":
        crf = 21 if height <= 1080 else 20
        preset = "medium" if (quality_mode in ("quality", "cpu") and height <= 1080) else "fast"
        args = [
            "-c:v", "libx265",
            "-preset", preset,
            "-crf", str(crf),
            "-profile:v", "main10",
            "-pix_fmt", "yuv420p10le",
            "-x265-params", "aq-mode=3",
        ]

    elif encoder["name"] == "hevc_nvenc":
        use_cuda_pipe = _can_cuda_hwaccel(src_codec, is_10bit)
        if use_cuda_pipe:
            prefix = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]

        if quality_mode == "quality":
            cq = 24 if height <= 720 else (23 if height <= 1080 else 22)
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
            cq = 25 if height <= 720 else (24 if height <= 1080 else 23)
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

    else:  # hevc_vaapi
        prefix = ["-vaapi_device", encoder["device"]]
        vaapi_10 = use_10bit and encoder.get("vaapi_10bit", False)
        pix = "p010" if vaapi_10 else "nv12"
        if quality_mode == "quality":
            qp = 22 if height <= 720 else (21 if height <= 1080 else 20)
            comp_level = "1"
        else:
            qp = 24 if height <= 720 else (23 if height <= 1080 else 22)
            comp_level = "4"
        args = [
            "-vf", f"format={pix},hwupload",
            "-c:v", "hevc_vaapi",
            "-rc_mode", "CQP",
            "-qp", str(qp),
            "-compression_level", comp_level,
        ]
        if vaapi_10:
            args += ["-profile:v", "main10"]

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
    """Build FFmpeg args targeting a specific video bitrate (kbps) on Linux."""
    maxrate = max(video_bitrate_kbps + 100, int(video_bitrate_kbps * 1.35))
    bufsize = maxrate * 2
    prefix: list[str] = []

    if quality_mode == "cpu" or encoder["name"] == "libx265":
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

    elif encoder["name"] == "hevc_nvenc":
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

    else:  # hevc_vaapi
        prefix = ["-vaapi_device", encoder["device"]]
        vaapi_10 = is_10bit and encoder.get("vaapi_10bit", False)
        pix = "p010" if vaapi_10 else "nv12"
        comp_level = "1" if quality_mode == "quality" else "4"
        args = [
            "-vf", f"format={pix},hwupload",
            "-c:v", "hevc_vaapi",
            "-rc_mode", "VBR",
            "-b:v", f"{video_bitrate_kbps}k",
            "-maxrate", f"{maxrate}k",
            "-bufsize", f"{bufsize}k",
            "-compression_level", comp_level,
        ]
        if vaapi_10:
            args += ["-profile:v", "main10"]

    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return (prefix, args)
