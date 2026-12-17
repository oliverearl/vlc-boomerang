#!/bin/sh
set -eu
cd "$(dirname "$0")"

case "$(uname -s)" in
    Darwin) data="$HOME/Library/Application Support/org.videolan.vlc" ;;
    Linux)  data="${XDG_DATA_HOME:-"$HOME/.local/share"}/vlc" ;;
    *) echo "This extension currently supports macOS and Linux." >&2; exit 1 ;;
esac

helper="$data/boomerang-playback"
extensions="$data/lua/extensions"
mkdir -p "$helper" "$extensions"
python3 -m venv "$helper/venv"
"$helper/venv/bin/python3" -m pip install --only-binary=:all: -r requirements.txt
install -m 644 boomerang.py "$helper/boomerang.py"
install -m 644 boomerang.lua "$extensions/boomerang.lua"
echo "Installed Boomerang Playback in $data. Restart VLC to load it."
