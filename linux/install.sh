#!/usr/bin/env bash
# Linux installer for gntools (Fedora-first, compatible with Debian/Ubuntu/Arch).
# Registers the `gntools` shell function in ~/.bashrc (and ~/.zshrc if present)
# with persistent directory changes, and checks dependencies.

set -euo pipefail

REPO_ROOT="$HOME/Documents/Git/public"
GNTOOLS_SCRIPT="$REPO_ROOT/gntools.py"

if [ ! -f "$GNTOOLS_SCRIPT" ]; then
    echo "Error: Could not find $GNTOOLS_SCRIPT"
    echo "Make sure this repository is cloned into: $REPO_ROOT"
    exit 1
fi

echo "=== gntools Linux Installer ==="
echo ""
echo "Checking dependencies..."

MISSING=()
for tool in python3 git ffmpeg yt-dlp; do
    if command -v "$tool" >/dev/null 2>&1; then
        echo "  [OK] $tool"
    else
        echo "  [MISSING] $tool"
        MISSING+=("$tool")
    fi
done

if [ "${#MISSING[@]}" -gt 0 ]; then
    echo ""
    echo "Some tools are missing: ${MISSING[*]}"
    if command -v dnf >/dev/null 2>&1; then
        echo "Fedora install commands (including RPM Fusion full FFmpeg + Intel VA-API):"
        echo "  sudo dnf install -y python3 git yt-dlp"
        echo "  sudo dnf install -y https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-\$(rpm -E %fedora).noarch.rpm"
        echo "  sudo dnf swap -y ffmpeg-free ffmpeg --allowerasing"
        echo "  sudo dnf install -y intel-media-driver libva-utils"
    elif command -v apt >/dev/null 2>&1; then
        echo "Debian/Ubuntu install command:"
        echo "  sudo apt update && sudo apt install -y python3 git ffmpeg yt-dlp intel-media-va-driver vainfo"
    elif command -v pacman >/dev/null 2>&1; then
        echo "Arch Linux install command:"
        echo "  sudo pacman -S --needed python git ffmpeg yt-dlp intel-media-driver libva-utils"
    fi
fi

START_MARKER="# >>> gntools >>>"
END_MARKER="# <<< gntools <<<"

read -r -d '' SHELL_BLOCK <<'EOF' || true
# >>> gntools >>>
gntools() {
    local script="$HOME/Documents/Git/public/gntools.py"
    if [ ! -f "$script" ]; then
        echo "gntools.py not found at $script" >&2
        return 1
    fi
    local cwd_file
    cwd_file="$(mktemp)"
    python3 "$script" --cwd-file "$cwd_file" "$@"
    local rc=$?
    if [ -f "$cwd_file" ]; then
        local new_dir
        new_dir="$(cat "$cwd_file")"
        rm -f "$cwd_file"
        if [ -n "$new_dir" ] && [ -d "$new_dir" ]; then
            cd -- "$new_dir" || true
        fi
    fi
    return $rc
}
# <<< gntools <<<
EOF

install_into_rc() {
    local rc_file="$1"
    touch "$rc_file"
    if grep -qF "$START_MARKER" "$rc_file"; then
        local tmp_file
        tmp_file="$(mktemp)"
        awk -v start="$START_MARKER" -v end="$END_MARKER" '
            $0 == start { skip=1; next }
            $0 == end   { skip=0; next }
            !skip       { print }
        ' "$rc_file" > "$tmp_file"
        mv "$tmp_file" "$rc_file"
    fi
    printf '\n%s\n' "$SHELL_BLOCK" >> "$rc_file"
    echo "  Updated: $rc_file"
}

echo ""
echo "Configuring shell profile..."
install_into_rc "$HOME/.bashrc"
if [ -f "$HOME/.zshrc" ] || command -v zsh >/dev/null 2>&1; then
    install_into_rc "$HOME/.zshrc"
fi

chmod +x "$REPO_ROOT"/*.py "$REPO_ROOT/linux/install.sh" 2>/dev/null || true

echo ""
echo "Done! Reload your shell (e.g. 'source ~/.bashrc') and run 'gntools' anywhere."
