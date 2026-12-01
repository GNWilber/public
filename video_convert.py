#!/usr/bin/env python3
"""
video_convert.py - Interactive FFmpeg video converter.
Loads the platform-specific encoder profile from:
  - windows/video_profile.py  (NVIDIA RTX NVENC HEVC + CPU fallback)
  - linux/video_profile.py    (Auto: NVENC -> Intel/AMD VA-API -> CPU libx265)
  - android/video_profile.py  (Termux ARM64 libx265)

Features:
  1. Compress to target file size in MB (keeps audio untouched when possible)
  2. Export embedded subtitles (only when supported by the selected file)
  3. Optimal movie compression (shrinks huge 30-40 GB remuxes/scans while staying
     visually transparent on TVs and projectors)
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv",
    ".m4v", ".ts", ".m2ts", ".mpg", ".mpeg", ".3gp",
}

# Audio codecs safe to stream-copy into MP4 containers with modern FFmpeg
MP4_SAFE_AUDIO = {"aac", "mp3", "ac3", "eac3", "opus", "alac", "flac", "mp2", "dts"}

TEXT_SUB_CODECS = {"subrip", "srt", "mov_text", "webvtt", "text"}
ASS_SUB_CODECS = {"ass", "ssa"}


def detect_platform() -> str:
    if sys.platform == "win32":
        return "windows"
    if (
        os.environ.get("TERMUX_VERSION")
        or "com.termux" in os.environ.get("PREFIX", "")
        or Path("/data/data/com.termux").exists()
    ):
        return "android"
    return "linux"


def load_video_profile():
    """Dynamically load `<platform>/video_profile.py`."""
    plat = detect_platform()
    profile_path = REPO_ROOT / plat / "video_profile.py"
    if not profile_path.is_file():
        raise FileNotFoundError(f"Missing platform video profile: {profile_path}")
    spec = importlib.util.spec_from_file_location(f"{plat}_video_profile", profile_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load video profile: {profile_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return plat, module


def format_size(num_bytes: int) -> str:
    mb = num_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB ({mb:.1f} MB)"
    return f"{mb:.2f} MB"


def format_duration(seconds: float) -> str:
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def probe_video(path: Path) -> dict | None:
    """Inspect media streams and metadata using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        print(f"ffprobe failed: {res.stderr.strip()}")
        return None
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError:
        return None


def parse_fps(video_stream: dict) -> float:
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = video_stream.get(key)
        if raw and "/" in raw:
            num, den = raw.split("/", 1)
            try:
                n, d = float(num), float(den)
                if d > 0 and n > 0:
                    fps = n / d
                    if 1.0 <= fps <= 240.0:
                        return fps
            except ValueError:
                pass
    return 30.0


def parse_stream_bps(stream: dict) -> int | None:
    """Extract stream bitrate in bits/sec from bit_rate or MKV tags."""
    raw = stream.get("bit_rate")
    if raw:
        try:
            val = int(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    tags = stream.get("tags") or {}
    for k, v in tags.items():
        if k.upper() == "BPS" or k.upper().startswith("BPS-"):
            try:
                val = int(v)
                if val > 0:
                    return val
            except ValueError:
                pass
    return None


def get_output_path(input_path: Path) -> Path:
    """Output is '<stem>-compressed.mkv' if source is MKV, otherwise '<stem>-compressed.mp4'."""
    out_ext = ".mkv" if input_path.suffix.lower() == ".mkv" else ".mp4"
    return input_path.with_name(f"{input_path.stem}-compressed{out_ext}")


def confirm_overwrite(output_path: Path) -> bool:
    if not output_path.exists():
        return True
    ans = input(f"\nOutput file '{output_path.name}' already exists. Overwrite? (y/N): ").strip().lower()
    return ans == "y"


def build_audio_args(audio_streams: list[dict], out_ext: str, force_reencode_kbps: int | None = None) -> list[str]:
    """Keep audio untouched (-c:a copy) unless MP4 container or target size requires re-encoding."""
    if not audio_streams:
        return ["-an"]
    if force_reencode_kbps is not None:
        return ["-c:a", "aac", "-b:a", f"{force_reencode_kbps}k"]
    if out_ext == ".mkv":
        return ["-c:a", "copy"]

    incompatible = [
        s.get("codec_name", "unknown")
        for s in audio_streams
        if (s.get("codec_name") or "").lower() not in MP4_SAFE_AUDIO
    ]
    if not incompatible:
        return ["-c:a", "copy"]

    print(f"\nNotice: Audio codec(s) {', '.join(set(incompatible))} cannot be stream-copied directly into MP4.")
    print("Re-encoding audio to high-quality AAC 256k for MP4 compatibility.")
    return ["-c:a", "aac", "-b:a", "256k"]


def run_ffmpeg_and_report(cmd: list[str], input_path: Path, output_path: Path) -> None:
    print("\nStarting FFmpeg...")
    print(f"Output: {output_path.name}\n")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        print(f"\nFFmpeg failed with exit code {res.returncode}.")
        return

    if output_path.exists():
        orig_size = input_path.stat().st_size
        new_size = output_path.stat().st_size
        saved_pct = (1.0 - (new_size / orig_size)) * 100.0 if orig_size > 0 else 0.0
        print("\n" + "=" * 54)
        print("  Conversion Complete!")
        print(f"  Original:   {format_size(orig_size)}")
        print(f"  Compressed: {format_size(new_size)}")
        if saved_pct >= 0:
            print(f"  Saved:      {saved_pct:.1f}%")
        else:
            print(f"  Note:       Output is {abs(saved_pct):.1f}% larger than original.")
        print("=" * 54)


def prompt_encoding_mode(encoder: dict) -> tuple[str | None, str]:
    """
    Unified speed vs quality mode selector used by BOTH Target Size and Optimal Movie modes.
    Returns (quality_mode, display_label) where quality_mode is 'fast', 'quality', 'cpu', or None.
    """
    print("\nSelect encoding mode:")
    if encoder.get("is_hw"):
        print(f"  1. Fast GPU        — {encoder['label']} (fastest, slightly larger file)")
        print(f"  2. Quality GPU     — {encoder['label']} (smaller file / better efficiency, ~20% slower)")
        print("  3. Best Size CPU   — CPU x265 10-bit (smallest file / best grain, slow — for short clips)")
        print("  0. Cancel")
        choice = input("\nSelect mode [1]: ").strip()
        if choice == "0":
            return (None, "")
        if choice in ("", "1"):
            return ("fast", f"Fast GPU ({encoder['label']})")
        if choice == "2":
            return ("quality", f"Quality GPU ({encoder['label']})")
        if choice == "3":
            return ("cpu", "CPU x265 10-bit (Best Size)")
        print("Invalid choice.")
        return (None, "")

    print(f"  1. Fast CPU        — {encoder['label']} (faster)")
    print(f"  2. Quality CPU     — {encoder['label']} (better compression, slower — for short clips)")
    print("  0. Cancel")
    choice = input("\nSelect mode [1]: ").strip()
    if choice == "0":
        return (None, "")
    if choice in ("", "1"):
        return ("fast", f"Fast CPU ({encoder['label']})")
    if choice == "2":
        return ("quality", f"Quality CPU ({encoder['label']})")
    print("Invalid choice.")
    return (None, "")


def action_target_size(
    input_path: Path,
    meta: dict,
    video_stream: dict,
    audio_streams: list[dict],
    profile,
) -> None:
    """Option 1: Compress video to approximate a user-specified target size in MB."""
    orig_bytes = input_path.stat().st_size
    orig_mb = orig_bytes / (1024 * 1024)
    duration = float((meta.get("format") or {}).get("duration") or 0.0)
    if duration <= 0:
        print("Error: Could not determine video duration.")
        return

    print(f"\nCurrent file size: {orig_mb:.2f} MB")
    while True:
        raw = input("Enter target size in MB (or press Enter to cancel): ").strip().replace(",", ".")
        if not raw:
            return
        try:
            target_mb = float(raw)
        except ValueError:
            print("Invalid number. Please enter a numeric size in MB.")
            continue

        if target_mb <= 0:
            print("Error: Target size must be greater than 0 MB.")
            continue
        if target_mb >= orig_mb:
            print(f"Error: Target size ({target_mb:.2f} MB) must be smaller than the original size ({orig_mb:.2f} MB).")
            continue
        break

    # Reserve ~5% headroom for container/muxing overhead so output stays at or below target
    target_bits = target_mb * 1024 * 1024 * 8 * 0.95

    # Estimate audio footprint when keeping audio untouched
    audio_bps = 0
    for stream in audio_streams:
        bps = parse_stream_bps(stream)
        audio_bps += bps if bps is not None else 192_000
    audio_bits = audio_bps * duration

    force_audio_kbps: int | None = None
    if audio_streams and audio_bits >= target_bits * 0.85:
        est_audio_mb = audio_bits / 8 / (1024 * 1024)
        print(f"\nWarning: Keeping original audio (~{est_audio_mb:.2f} MB) leaves almost no space for video in {target_mb:.2f} MB.")
        print("  1. Compress audio to AAC 96k so video fits comfortably")
        print("  2. Cancel and choose a larger target size")
        sub_choice = input("Select option (1/2): ").strip()
        if sub_choice != "1":
            return
        force_audio_kbps = 96
        audio_bits = 96_000 * len(audio_streams) * duration

    video_bits = target_bits - audio_bits
    video_bitrate_kbps = int(video_bits / duration / 1000)
    if video_bitrate_kbps < 100:
        print("Error: Target size is too small for this video's duration.")
        return

    output_path = get_output_path(input_path)
    if not confirm_overwrite(output_path):
        return

    pix_fmt = (video_stream.get("pix_fmt") or "").lower()
    is_10bit = "10le" in pix_fmt or "p010" in pix_fmt
    src_codec = (video_stream.get("codec_name") or "").lower()
    encoder = profile.detect_encoder(is_10bit=is_10bit)

    quality_mode, active_label = prompt_encoding_mode(encoder)
    if not quality_mode:
        return

    print(f"\nEncoder:        {active_label}")
    print(f"Target video:   ~{video_bitrate_kbps} kbps")
    print(f"Audio:          {'AAC 96k' if force_audio_kbps else 'Copy (untouched)'}")

    out_ext = output_path.suffix.lower()
    prefix_args, video_args = profile.build_target_size_args(
        encoder=encoder,
        video_bitrate_kbps=video_bitrate_kbps,
        is_10bit=is_10bit,
        out_ext=out_ext,
        quality_mode=quality_mode,
        src_codec=src_codec,
    )
    audio_args = build_audio_args(audio_streams, out_ext, force_reencode_kbps=force_audio_kbps)

    cmd = ["ffmpeg", "-y", "-hide_banner", *prefix_args, "-i", str(input_path)]
    if out_ext == ".mkv":
        cmd += ["-map", "0:v:0", "-map", "0:a?", "-map", "0:s?", "-map_chapters", "0"]
        cmd += [*video_args, *audio_args, "-c:s", "copy"]
    else:
        cmd += ["-map", "0:v:0", "-map", "0:a?", "-map_chapters", "0"]
        cmd += [*video_args, *audio_args, "-movflags", "+faststart"]
    cmd.append(str(output_path))

    run_ffmpeg_and_report(cmd, input_path, output_path)


def action_export_subtitles(input_path: Path, sub_streams: list[dict]) -> None:
    """Option 2: Export one or all subtitle tracks from the selected video file."""
    if not sub_streams:
        print("\nThis video file does not contain any embedded subtitle tracks.")
        return

    print("\n--- Embedded Subtitle Tracks ---")
    for idx, s in enumerate(sub_streams, start=1):
        tags = s.get("tags") or {}
        lang = tags.get("language") or "und"
        title = tags.get("title") or ""
        codec = s.get("codec_name") or "unknown"
        disp = s.get("disposition") or {}
        flags = []
        if disp.get("default"):
            flags.append("default")
        if disp.get("forced"):
            flags.append("forced")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        title_str = f" - {title}" if title else ""
        print(f"  {idx}. [{lang}] ({codec}){title_str}{flag_str}")

    print("  a. Export ALL subtitle tracks")
    print("  0. Cancel")

    choice = input("\nSelect subtitle track: ").strip().lower()
    if choice in ("", "0"):
        return

    if choice == "a":
        selected_indices = list(range(len(sub_streams)))
    elif choice.isdigit() and 1 <= int(choice) <= len(sub_streams):
        selected_indices = [int(choice) - 1]
    else:
        print("Invalid choice.")
        return

    for sub_idx in selected_indices:
        stream = sub_streams[sub_idx]
        codec = (stream.get("codec_name") or "").lower()
        lang = ((stream.get("tags") or {}).get("language") or "und").replace("/", "_")

        if codec in ASS_SUB_CODECS:
            ext, codec_args = ".ass", ["-c:s", "copy"]
        elif codec in TEXT_SUB_CODECS:
            ext, codec_args = ".srt", ["-c:s", "srt"]
        elif codec == "hdmv_pgs_subtitle":
            ext, codec_args = ".sup", ["-c:s", "copy"]
        else:
            ext, codec_args = ".mks", ["-c:s", "copy"]

        suffix = f".{lang}" if len(selected_indices) == 1 and len(sub_streams) == 1 else f".{lang}.{sub_idx + 1}"
        out_path = input_path.with_name(f"{input_path.stem}{suffix}{ext}")

        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
            "-i", str(input_path),
            "-map", f"0:s:{sub_idx}",
            *codec_args,
            str(out_path),
        ]
        print(f"Exporting track {sub_idx + 1} ({lang}, {codec}) -> {out_path.name}")
        res = subprocess.run(cmd, check=False)
        if res.returncode == 0:
            print(f"  Saved: {out_path.name}")
            if codec == "hdmv_pgs_subtitle":
                print("  Note: PGS subtitles are image-based (.sup) and cannot be converted directly to .srt without OCR.")
        else:
            print(f"  Failed to export track {sub_idx + 1}.")


def action_optimal_movie(
    input_path: Path,
    video_stream: dict,
    audio_streams: list[dict],
    profile,
    plat: str,
) -> None:
    """Option 3: Visually transparent compression for large 30-40 GB film scans / remuxes."""
    width = int(video_stream.get("width") or 1920)
    height = int(video_stream.get("height") or 1080)
    fps = parse_fps(video_stream)
    pix_fmt = (video_stream.get("pix_fmt") or "").lower()
    color_transfer = (video_stream.get("color_transfer") or "").lower()
    src_codec = (video_stream.get("codec_name") or "").lower()
    is_10bit = "10le" in pix_fmt or "p010" in pix_fmt
    is_hdr = color_transfer in ("smpte2084", "arib-std-b67")

    output_path = get_output_path(input_path)
    if not confirm_overwrite(output_path):
        return

    print("\nDetecting optimal encoder for this device...")
    encoder = profile.detect_encoder(is_10bit=is_10bit or is_hdr)

    quality_mode, active_label = prompt_encoding_mode(encoder)
    if not quality_mode:
        return

    out_ext = output_path.suffix.lower()
    prefix_args, video_args = profile.build_optimal_movie_args(
        encoder=encoder,
        width=width,
        height=height,
        fps=fps,
        is_10bit=is_10bit,
        is_hdr=is_hdr,
        out_ext=out_ext,
        quality_mode=quality_mode,
        src_codec=src_codec,
    )
    audio_args = build_audio_args(audio_streams, out_ext)

    print(f"\nEncoder:     {active_label}")
    print(f"Source:      {width}x{height} @ {fps:.2f} fps ({'10-bit' if is_10bit else '8-bit'}{', HDR' if is_hdr else ''})")
    print(f"Container:   {out_ext.lstrip('.').upper()} ({'keeps all audio & subtitles' if out_ext == '.mkv' else 'keeps audio'})")
    print(f"Output file: {output_path.name}")
    if plat == "linux" and not encoder.get("is_hw"):
        print("Tip: On Fedora with Intel iGPU, install RPM Fusion ffmpeg + intel-media-driver to enable hardware VA-API.")

    confirm = input("\nStart encoding? (Y/n): ").strip().lower()
    if confirm == "n":
        return

    cmd = ["ffmpeg", "-y", "-hide_banner", *prefix_args, "-i", str(input_path)]
    if out_ext == ".mkv":
        cmd += ["-map", "0:v:0", "-map", "0:a?", "-map", "0:s?", "-map_chapters", "0"]
        cmd += [*video_args, *audio_args, "-c:s", "copy"]
    else:
        cmd += ["-map", "0:v:0", "-map", "0:a?", "-map_chapters", "0"]
        cmd += [*video_args, *audio_args, "-movflags", "+faststart"]
    cmd.append(str(output_path))

    run_ffmpeg_and_report(cmd, input_path, output_path)


def main() -> None:
    print("\n--- Video Converter (FFmpeg) ---")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: 'ffmpeg' and 'ffprobe' must be installed and available in PATH.")
        print("Check the README for your OS to see installation instructions.")
        return

    plat, profile = load_video_profile()
    cwd = Path.cwd()

    videos = sorted(
        [p for p in cwd.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS],
        key=lambda p: p.name.lower(),
    )

    if not videos:
        print(f"No video files found in: {cwd}")
        return

    print(f"\nVideo files in {cwd}:")
    for idx, vid in enumerate(videos, start=1):
        print(f"  {idx}. {vid.name}  [{format_size(vid.stat().st_size)}]")
    print("  0. Cancel")

    choice = input("\nSelect video file: ").strip()
    if choice in ("", "0"):
        return
    if not choice.isdigit() or not (1 <= int(choice) <= len(videos)):
        print("Invalid choice.")
        return

    input_path = videos[int(choice) - 1]
    meta = probe_video(input_path)
    if not meta:
        return

    streams = meta.get("streams") or []
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    sub_streams = [s for s in streams if s.get("codec_type") == "subtitle"]

    if not video_streams:
        print("Error: Selected file does not contain a valid video stream.")
        return

    v0 = video_streams[0]
    duration = float((meta.get("format") or {}).get("duration") or 0.0)
    fps = parse_fps(v0)

    print("\n" + "-" * 54)
    print(f"  File:      {input_path.name}")
    print(f"  Size:      {format_size(input_path.stat().st_size)}")
    print(f"  Duration:  {format_duration(duration)}")
    print(f"  Video:     {v0.get('width')}x{v0.get('height')} @ {fps:.2f} fps ({v0.get('codec_name')})")
    print(f"  Audio:     {len(audio_streams)} track(s)")
    print(f"  Subtitles: {len(sub_streams)} track(s)")
    print("-" * 54)
    print("  1. Compress to target size (MB)")
    if sub_streams:
        print(f"  2. Export subtitles ({len(sub_streams)} track(s) found)")
    else:
        print("  2. Export subtitles [Unavailable - no subtitle tracks in file]")
    print("  3. Optimal movie compression (high quality, compact size)")
    print("  0. Back")

    action = input("\nSelect action: ").strip()
    if action == "1":
        action_target_size(input_path, meta, v0, audio_streams, profile)
    elif action == "2":
        action_export_subtitles(input_path, sub_streams)
    elif action == "3":
        action_optimal_movie(input_path, v0, audio_streams, profile, plat)
    elif action in ("", "0"):
        return
    else:
        print("Invalid choice.")


if __name__ == "__main__":
    main()
