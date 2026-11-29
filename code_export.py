#!/usr/bin/env python3
"""
code_export.py - Export all text files in the current directory (optionally recursively)
into a single Markdown file named `code_export.md`.

Sorting rule:
  1. Text files directly in the current directory, sorted alphabetically.
  2. Subfolders sorted alphabetically, applying the same rule recursively
     (files first, then subfolders).
"""

from __future__ import annotations

import re
from pathlib import Path

OUTPUT_FILENAME = "code_export.md"

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "venv",
    ".venv",
    "env",
    ".env",
    ".idea",
    ".vscode",
    ".vs",
    ".gradle",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "dist",
    "build",
    "out",
    "target",
    "bin",
    "obj",
    "coverage",
    ".cache",
    ".terraform",
}

# Fast reject for common binary file extensions
BINARY_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bin", ".obj", ".o", ".a", ".lib", ".pdb",
    ".ilk", ".exp", ".msi", ".apk", ".aab", ".deb", ".rpm", ".dmg", ".iso", ".img",
    ".pyc", ".pyo", ".pyd", ".class", ".jar", ".war", ".ear", ".wasm",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tiff", ".tif",
    ".psd", ".heic", ".avif", ".icns",
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv", ".m4v", ".ts", ".m2ts",
    ".mpg", ".mpeg", ".3gp",
    ".mp3", ".wav", ".flac", ".ogg", ".aac", ".m4a", ".opus", ".wma",
    ".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz", ".zst",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods",
    ".ttf", ".otf", ".woff", ".woff2", ".eot",
    ".db", ".sqlite", ".sqlite3", ".mdb", ".parquet", ".pkl", ".pickle",
    ".npy", ".npz", ".pt", ".pth", ".onnx", ".safetensors", ".gguf", ".suo",
}

LANGUAGE_MAP = {
    ".py": "python",
    ".pyw": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".cs": "csharp",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".rs": "rust",
    ".go": "go",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "zsh",
    ".ps1": "powershell",
    ".psm1": "powershell",
    ".bat": "bat",
    ".cmd": "bat",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".sass": "sass",
    ".less": "less",
    ".xml": "xml",
    ".svg": "xml",
    ".json": "json",
    ".jsonc": "jsonc",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".ini": "ini",
    ".cfg": "ini",
    ".conf": "conf",
    ".sql": "sql",
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".csv": "csv",
    ".lua": "lua",
    ".r": "r",
    ".dart": "dart",
    ".vue": "vue",
    ".svelte": "svelte",
    ".dockerfile": "dockerfile",
    ".tf": "hcl",
    ".properties": "properties",
    ".gradle": "groovy",
    ".groovy": "groovy",
    ".cmake": "cmake",
}

FILENAME_LANGUAGE_MAP = {
    "dockerfile": "dockerfile",
    "makefile": "makefile",
    "cmakelists.txt": "cmake",
    "jenkinsfile": "groovy",
    ".gitignore": "gitignore",
    ".gitattributes": "gitattributes",
    ".editorconfig": "ini",
    ".bashrc": "bash",
    ".zshrc": "zsh",
}


def is_text_file(path: Path) -> bool:
    """Detect whether a file is a plain-text file without relying on an extension whitelist."""
    if path.suffix.lower() in BINARY_EXTENSIONS:
        return False

    try:
        with path.open("rb") as f:
            chunk = f.read(8192)
    except OSError:
        return False

    if not chunk:
        return True

    # Handle UTF-16 / UTF-32 BOMs
    if chunk.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        try:
            chunk.decode("utf-32")
            return True
        except UnicodeDecodeError:
            return False
    if chunk.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            chunk.decode("utf-16")
            return True
        except UnicodeDecodeError:
            return False

    # NUL bytes strongly indicate a binary file
    if b"\x00" in chunk:
        return False

    # Try strict UTF-8 decode (allowing up to 3 trailing bytes split mid-codepoint at 8KB boundary)
    utf8_ok = False
    for trim in range(4):
        sample = chunk if trim == 0 else chunk[:-trim]
        if not sample:
            break
        try:
            sample.decode("utf-8")
            utf8_ok = True
            break
        except UnicodeDecodeError:
            continue

    # Check control-character ratio (allow \t=9, \n=10, \f=12, \r=13, ESC=27)
    allowed_ctrl = {9, 10, 12, 13, 27}
    ctrl_count = sum(1 for b in chunk if b < 32 and b not in allowed_ctrl)
    if ctrl_count / len(chunk) > 0.05:
        return False

    if utf8_ok:
        return True

    # Fallback for non-UTF-8 text encodings (e.g. Windows-1250 / Latin-1)
    high_or_ctrl = sum(1 for b in chunk if (b < 32 and b not in allowed_ctrl) or b == 127)
    return (high_or_ctrl / len(chunk)) <= 0.05


def collect_text_files(directory: Path, recursive: bool, output_path: Path) -> list[Path]:
    """
    Collect text files in exact order:
      - Files directly in `directory` sorted alphabetically (case-insensitive)
      - Then each subfolder sorted alphabetically (case-insensitive), recursively
    """
    try:
        entries = list(directory.iterdir())
    except OSError:
        return []

    files: list[Path] = []
    subdirs: list[Path] = []

    for entry in entries:
        if entry.is_symlink():
            continue
        if entry.is_file():
            try:
                if entry.resolve() == output_path:
                    continue
            except OSError:
                continue
            files.append(entry)
        elif entry.is_dir():
            if entry.name not in IGNORED_DIRS:
                subdirs.append(entry)

    files.sort(key=lambda p: p.name.lower())
    subdirs.sort(key=lambda p: p.name.lower())

    result = [f for f in files if is_text_file(f)]

    if recursive:
        for subdir in subdirs:
            result.extend(collect_text_files(subdir, True, output_path))

    return result


def detect_language(path: Path) -> str:
    """Return a Markdown syntax-highlighting language tag for the file."""
    lower_name = path.name.lower()
    if lower_name in FILENAME_LANGUAGE_MAP:
        return FILENAME_LANGUAGE_MAP[lower_name]
    ext = path.suffix.lower()
    if ext in LANGUAGE_MAP:
        return LANGUAGE_MAP[ext]
    return ext.lstrip(".")


def choose_fence(content: str) -> str:
    """Return a backtick fence longer than any backtick sequence inside content."""
    runs = re.findall(r"`+", content)
    longest = max((len(r) for r in runs), default=0)
    return "`" * max(3, longest + 1)


def read_text_safely(path: Path) -> str:
    """Read file text handling UTF-8, UTF-16, and legacy encodings gracefully."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return raw.decode("utf-32", errors="replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def main() -> None:
    cwd = Path.cwd()
    output_path = (cwd / OUTPUT_FILENAME).resolve()

    print("\n--- Code Exporter ---")
    print(f"Directory: {cwd}")
    print("  1. Current folder only")
    print("  2. Current folder and all subfolders (recursive)")
    print("  0. Cancel")

    choice = ""
    while choice not in ("1", "2", "0"):
        choice = input("\nSelect scope (1/2/0): ").strip()

    if choice == "0":
        return

    recursive = choice == "2"
    print("\nScanning for text files...")
    files = collect_text_files(cwd, recursive, output_path)

    if not files:
        print("No text files found matching the criteria.")
        return

    print(f"Found {len(files)} text file(s). Writing to {OUTPUT_FILENAME}...")

    exported = 0
    with output_path.open("w", encoding="utf-8", newline="\n") as md:
        for file_path in files:
            rel_path = file_path.relative_to(cwd).as_posix()
            lang = detect_language(file_path)
            try:
                content = read_text_safely(file_path)
            except Exception as exc:
                print(f"  [SKIP] {rel_path}: {exc}")
                continue

            fence = choose_fence(content)
            md.write(f"## {rel_path}\n\n")
            md.write(f"{fence}{lang}\n")
            md.write(content)
            if content and not content.endswith("\n"):
                md.write("\n")
            md.write(f"{fence}\n\n")
            print(f"  + {rel_path}")
            exported += 1

    print(f"\nDone! Exported {exported} file(s) to {output_path}")


if __name__ == "__main__":
    main()
