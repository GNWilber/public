#!/usr/bin/env python3
"""
gntools - Cross-platform CLI toolbox and directory navigator.
Supports Windows 11, Linux (Fedora and others), and Android (Termux).
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

# Avoid creating __pycache__/*.pyc files inside the synced Git repo
sys.dont_write_bytecode = True

# Prevent UnicodeEncodeError on Windows terminals with Korean/Polish/emoji filenames
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def term_rule(char: str = "-") -> str:
    cols = shutil.get_terminal_size(fallback=(50, 24)).columns
    return char * max(24, min(50, cols - 1))


def detect_platform() -> str:
    """Return 'windows', 'android', or 'linux'."""
    if sys.platform == "win32":
        return "windows"
    if (
        os.environ.get("TERMUX_VERSION")
        or "com.termux" in os.environ.get("PREFIX", "")
        or Path("/data/data/com.termux").exists()
    ):
        return "android"
    return "linux"


def platform_label(plat: str) -> str:
    labels = {
        "windows": "Windows",
        "linux": "Linux",
        "android": "Android (Termux)",
    }
    return labels.get(plat, plat)


def get_android_shared_dir() -> Path:
    """Return Android's shared internal storage root in Termux."""
    home = Path.home()
    for candidate in (home / "storage" / "shared", Path("/storage/emulated/0")):
        if candidate.exists():
            return candidate
    return home / "storage" / "shared"


def get_documents_dir(plat: str) -> Path:
    """Resolve the Documents directory consistently across Windows, Linux, and Termux."""
    home = Path.home()
    if plat == "android":
        shared = get_android_shared_dir()
        for candidate in (
            shared / "Documents",
            home / "Documents",
            home / "storage" / "documents",
        ):
            if candidate.exists():
                return candidate
        return shared / "Documents"
    return home / "Documents"


def get_downloads_dir(plat: str) -> Path:
    """Resolve the Downloads directory consistently across Windows, Linux, and Termux."""
    home = Path.home()
    if plat == "android":
        shared = get_android_shared_dir()
        for candidate in (
            shared / "Download",
            Path("/storage/emulated/0/Download"),
            Path("/sdcard/Download"),
            shared / "Downloads",
            home / "storage" / "downloads",
        ):
            if candidate.is_dir():
                return candidate
        return shared / "Download"
    return home / "Downloads"


def get_shortcuts(plat: str) -> list[tuple[str, Path]]:
    """Return popular path shortcuts for the detected platform."""
    home = Path.home()
    docs = get_documents_dir(plat)
    downloads = get_downloads_dir(plat)

    if plat == "android":
        shared = get_android_shared_dir()
        shortcuts = [
            ("Documents", docs),
            ("Downloads", downloads),
            ("Git (Documents/Git)", docs / "Git"),
            ("gntools Repo (Documents/Git/public)", docs / "Git" / "public"),
            ("Internal Storage (shared)", shared),
            ("Termux Home (~)", home),
        ]
    else:
        shortcuts = [
            ("Documents", docs),
            ("Downloads", downloads),
            ("Git (Documents/Git)", docs / "Git"),
            ("gntools Repo (Documents/Git/public)", docs / "Git" / "public"),
            ("Desktop", home / "Desktop"),
            ("Home (~)", home),
        ]
    return shortcuts


def menu_shortcuts(plat: str) -> None:
    """Option 1: Jump to a popular directory shortcut."""
    shortcuts = get_shortcuts(plat)
    print("\n--- Quick Shortcuts ---")
    for idx, (label, path) in enumerate(shortcuts, start=1):
        status = "" if path.exists() else " [missing]"
        print(f"  {idx}. {label}{status}")
    print("  0. Back")

    choice = input("\nSelect shortcut: ").strip()
    if choice in ("", "0"):
        return
    if not choice.isdigit():
        print("Invalid choice.")
        return

    idx = int(choice)
    if 1 <= idx <= len(shortcuts):
        _, target = shortcuts[idx - 1]
        if target.is_dir():
            try:
                os.chdir(target)
            except OSError as exc:
                print(f"Could not open {target}: {exc}")
        else:
            print(f"Directory does not exist: {target}")
    else:
        print("Invalid choice.")


def menu_enter_subdirectory() -> None:
    """Option 2: List subdirectories of the current directory and enter one."""
    show_hidden = False
    while True:
        cwd = Path.cwd()
        try:
            all_dirs = sorted(
                [p for p in cwd.iterdir() if p.is_dir()],
                key=lambda p: p.name.lower(),
            )
        except OSError as exc:
            print(f"Could not read directory: {exc}")
            return

        visible_dirs = [d for d in all_dirs if show_hidden or not d.name.startswith(".")]
        hidden_count = len(all_dirs) - len([d for d in all_dirs if not d.name.startswith(".")])

        print(f"\n--- Subdirectories of: {cwd} ---")
        if not visible_dirs:
            print("  (No subdirectories found)")
        else:
            for idx, d in enumerate(visible_dirs, start=1):
                print(f"  {idx}. {d.name}/")

        if hidden_count > 0:
            toggle_label = "Hide" if show_hidden else f"Show ({hidden_count})"
            print(f"  h. {toggle_label} hidden folders")
        print("  0. Back")

        choice = input("\nSelect folder: ").strip().lower()
        if choice in ("", "0"):
            return
        if choice == "h" and hidden_count > 0:
            show_hidden = not show_hidden
            continue
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(visible_dirs):
                target = visible_dirs[idx - 1]
                try:
                    os.chdir(target)
                    return
                except OSError as exc:
                    print(f"Could not enter {target}: {exc}")
                    return
        print("Invalid choice.")


def go_parent_directory() -> None:
    """Option 3: Navigate one directory up (cd ..)."""
    cwd = Path.cwd()
    parent = cwd.parent
    if parent == cwd:
        print("\nAlready at the filesystem root.")
        return
    try:
        os.chdir(parent)
    except OSError as exc:
        print(f"Could not move to parent directory: {exc}")


def run_tool(module_name: str) -> None:
    """Dynamically import and run a tool's main() function."""
    try:
        module = __import__(module_name)
        module.main()
    except KeyboardInterrupt:
        print("\nCancelled.")
    except Exception as exc:
        print(f"\nError running {module_name}: {exc}")


def save_cwd(cwd_file: str | None) -> None:
    """Write the current working directory to cwd_file so the shell wrapper can cd into it."""
    if not cwd_file:
        return
    try:
        Path(cwd_file).write_text(str(Path.cwd()), encoding="utf-8")
    except OSError:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="gntools interactive CLI menu")
    parser.add_argument(
        "--cwd-file",
        help="Path to a temporary file where the final working directory is written on exit.",
    )
    args = parser.parse_args()

    plat = detect_platform()
    plat_name = platform_label(plat)

    if plat == "android":
        default_dir = get_downloads_dir(plat)
        if default_dir.is_dir():
            try:
                os.chdir(default_dir)
            except OSError:
                pass

    try:
        while True:
            cwd = Path.cwd()
            eq = term_rule("=")
            dash = term_rule("-")
            print(f"\n{eq}")
            print(f" gntools [{plat_name}]")
            print(f" {cwd}")
            print(eq)
            print(" 1. Shortcuts (Docs, Downloads, Git)")
            print(" 2. Enter subfolder")
            print(" 3. Go up one level (cd ..)")
            print(dash)
            print(" 4. Download Video (yt-dlp)")
            print(" 5. Video Tools (ffmpeg)")
            print(" 6. Export Code (code_export.md)")
            print(" 7. Git Helper (GitHub / Git)")
            print(dash)
            print(" 0. Exit")

            choice = input("\nChoose an option: ").strip()

            if choice == "1":
                menu_shortcuts(plat)
            elif choice == "2":
                menu_enter_subdirectory()
            elif choice == "3":
                go_parent_directory()
            elif choice == "4":
                run_tool("ytdlp_download")
            elif choice == "5":
                run_tool("video_convert")
            elif choice == "6":
                run_tool("code_export")
            elif choice == "7":
                run_tool("git_helper")
            elif choice in ("0", "q", "exit"):
                break
            else:
                print("Invalid option. Please enter a number from the menu.")
    except KeyboardInterrupt:
        print("\nExiting gntools.")
    finally:
        save_cwd(args.cwd_file)


if __name__ == "__main__":
    main()
