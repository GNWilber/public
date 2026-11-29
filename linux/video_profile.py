#!/usr/bin/env python3
"""
linux/video_profile.py - Video encoding profile for Linux (Fedora and other distros).
Automatically detects available hardware acceleration in priority order:
  1. NVIDIA NVENC (hevc_nvenc 10-bit)
  2. Intel / AMD VA-API (hevc_vaapi via /dev/dri/renderD*, 10-bit if supported)
  3. CPU libx265 10-bit fallback (software, excellent quality per GB)
"""

from __future__ import annotations

import glob
import subprocess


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


def detect_encoder(is_10bit: bool = False) -> dict:
    """Auto-detect NVENC -> VA-API (Intel/AMD iGPU) -> CPU libx265."""
    if _probe_nvenc():
        return {
            "name": "hevc_nvenc",
            "label": "NVIDIA NVENC HEVC 10-bit (Hardware)",
            "is_hw": True,
            "device": None,
            "vaapi_10bit": False,
        }

    render_nodes = sorted(glob.glob("/dev/dri/renderD*"))
    for node in render_nodes:
        if _probe_vaapi(node, use_10bit=True):
            return {
                "name": "hevc_vaapi",
                "label": f"Intel/AMD VA-API HEVC 10-bit ({node})",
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
        "label": "CPU x265 10-bit (Software - no working GPU HEVC encoder detected)",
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
) -> tuple[list[str], list[str]]:
    """
    Build FFmpeg args for visually transparent movie compression on Linux.
    quality_mode:
      - 'fast': Detected GPU encoder (NVENC/VA-API) or CPU medium fallback
      - 'best': Software CPU libx265 10-bit slow (smallest file, best film grain)
    """
    prefix: list[str] = []

    if quality_mode == "best" or encoder["name"] == "libx265":
        crf = 20 if height <= 1080 else 19
        preset = "slow" if quality_mode == "best" else "medium"
        args = [
            "-c:v", "libx265",
            "-preset", preset,
            "-crf", str(crf),
            "-profile:v", "main10",
            "-pix_fmt", "yuv420p10le",
            "-x265-params", "aq-mode=3",
        ]

    elif encoder["name"] == "hevc_nvenc":
        high_fps = fps > 35.0
        if height <= 720:
            cq, maxrate = (22, 8 if high_fps else 6)
        elif height <= 1080:
            cq, maxrate = (21, 16 if high_fps else 12)
        elif height <= 1440:
            cq, maxrate = (20, 32 if high_fps else 22)
        else:
            cq, maxrate = (19, 65 if high_fps else 50)

        args = [
            "-c:v", "hevc_nvenc",
            "-preset", "p7",
            "-tune", "hq",
            "-profile:v", "main10",
            "-pix_fmt", "p010le",
            "-rc", "vbr",
            "-cq", str(cq),
            "-qmin", "14",
            "-qmax", "28",
            "-b:v", "0",
            "-maxrate", f"{maxrate}M",
            "-bufsize", f"{maxrate * 2}M",
            "-multipass", "fullres",
            "-spatial-aq", "1",
            "-aq-strength", "8",
            "-temporal-aq", "1",
            "-rc-lookahead", "32",
            "-bf", "4",
            "-b_ref_mode", "middle",
        ]

    else:  # hevc_vaapi
        prefix = ["-vaapi_device", encoder["device"]]
        vaapi_10 = encoder.get("vaapi_10bit", False)
        pix = "p010" if vaapi_10 else "nv12"
        qp = 22 if height <= 720 else (21 if height <= 1080 else (20 if height <= 1440 else 19))
        args = [
            "-vf", f"format={pix},hwupload",
            "-c:v", "hevc_vaapi",
            "-rc_mode", "CQP",
            "-qp", str(qp),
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
) -> tuple[list[str], list[str]]:
    """Build FFmpeg args targeting a specific video bitrate (kbps) on Linux."""
    maxrate = max(video_bitrate_kbps + 100, int(video_bitrate_kbps * 1.35))
    bufsize = maxrate * 2
    prefix: list[str] = []

    if encoder["name"] == "hevc_nvenc":
        args = [
            "-c:v", "hevc_nvenc",
            "-preset", "p7",
            "-tune", "hq",
            "-profile:v", "main10",
            "-pix_fmt", "p010le",
            "-rc", "vbr",
            "-b:v", f"{video_bitrate_kbps}k",
            "-maxrate", f"{maxrate}k",
            "-bufsize", f"{bufsize}k",
            "-multipass", "fullres",
            "-spatial-aq", "1",
            "-temporal-aq", "1",
            "-rc-lookahead", "32",
        ]

    elif encoder["name"] == "hevc_vaapi":
        prefix = ["-vaapi_device", encoder["device"]]
        vaapi_10 = encoder.get("vaapi_10bit", False)
        pix = "p010" if vaapi_10 else "nv12"
        args = [
            "-vf", f"format={pix},hwupload",
            "-c:v", "hevc_vaapi",
            "-rc_mode", "VBR",
            "-b:v", f"{video_bitrate_kbps}k",
            "-maxrate", f"{maxrate}k",
            "-bufsize", f"{bufsize}k",
        ]
        if vaapi_10:
            args += ["-profile:v", "main10"]

    else:
        args = [
            "-c:v", "libx265",
            "-preset", "medium",
            "-profile:v", "main10",
            "-pix_fmt", "yuv420p10le",
            "-b:v", f"{video_bitrate_kbps}k",
            "-maxrate", f"{maxrate}k",
            "-bufsize", f"{bufsize}k",
        ]

    if out_ext == ".mp4":
        args += ["-tag:v", "hvc1"]

    return (prefix, args)
