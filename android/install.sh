#!/usr/bin/env bash
# Android (Termux) installer for gntools (Samsung Galaxy S25).
# - Verifies Termux storage access and symlinks ~/Documents -> ~/storage/documents
# - Checks/installs python, git, ffmpeg, and yt-dlp
# - Registers the `gntools` shell function with persistent directory changes

set -euo pipefail

echo "=== gntools Android (Termux) Installer ==="

if [ ! -d "$HOME/storage/shared" ]; then
    echo ""
    echo "Termux storage is not set up yet. Running 'termux-setup-storage'..."
    echo "Please grant storage permission on your phone, then re-run this script if needed."
    termux-setup-storage || true
    sleep 2
fi

DOCS_DIR="$HOME/storage/shared/Documents"
if [ -d "$DOCS_DIR" ] && [ ! -e "$HOME/Documents" ]; then
    ln -s "$DOCS_DIR" "$HOME/Documents"
    echo "Created symlink: ~/Documents -> ~/storage/shared/Documents"
fi

REPO_ROOT="$HOME/storage/shared/Documents/Git/public"
if [ ! -f "$REPO_ROOT/gntools.py" ] && [ -f "$HOME/Documents/Git/public/gntools.py" ]; then
    REPO_ROOT="$HOME/Documents/Git/public"
fi

if [ ! -f "$REPO_ROOT/gntools.py" ]; then
    echo "Error: Could not find gntools.py in ~/storage/shared/Documents/Git/public"
    echo "Clone the repository into ~/storage/shared/Documents/Git/public first."
    exit 1
fi

echo ""
echo "Checking dependencies..."
NEED_PKG=()
for pair in "python3:python" "git:git" "ffmpeg:ffmpeg"; do
    bin="${pair%%:*}"
    pkg_name="${pair##*:}"
    if command -v "$bin" >/dev/null 2>&1; then
        echo "  [OK] $bin"
    else
        echo "  [MISSING] $bin (pkg: $pkg_name)"
        NEED_PKG+=("$pkg_name")
    fi
done

if [ "${#NEED_PKG[@]}" -gt 0 ]; then
    echo ""
    read -r -p "Install missing Termux packages (${NEED_PKG[*]}) now? [Y/n]: " ans
    if [ "${ans:-y}" != "n" ] && [ "${ans:-y}" != "N" ]; then
        pkg update -y
        pkg install -y "${NEED_PKG[@]}"
    fi
fi

if command -v yt-dlp >/dev/null 2>&1; then
    echo "  [OK] yt-dlp"
else
    echo "  [MISSING] yt-dlp"
    read -r -p "Install yt-dlp via pip now? [Y/n]: " ans
    if [ "${ans:-y}" != "n" ] && [ "${ans:-y}" != "N" ]; then
        pip install -U yt-dlp
    fi
fi

START_MARKER="# >>> gntools >>>"
END_MARKER="# <<< gntools <<<"

read -r -d '' SHELL_BLOCK <<'EOF' || true
# >>> gntools >>>
gntools() {
    local script="$HOME/storage/shared/Documents/Git/public/gntools.py"
    if [ ! -f "$script" ]; then
        script="$HOME/Documents/Git/public/gntools.py"
    fi
    if [ ! -f "$script" ]; then
        echo "gntools.py not found in ~/storage/shared/Documents/Git/public" >&2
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

echo ""
echo "Done! Restart Termux (or run 'source ~/.bashrc') and type 'gntools' anywhere."
