#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
# Adds WebMaker 98 to your applications menu (no root needed).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
chmod +x "$HERE/webmaker98.sh"
mkdir -p "$HOME/.local/share/applications" "$HOME/.local/share/icons"
python3 -c "import sys; sys.path.insert(0, '$HERE'); from webmaker98 import art; art.clipart('globe')[0][0].resize((128,128)).save('$HOME/.local/share/icons/webmaker98.png')"
cat > "$HOME/.local/share/applications/webmaker98.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=WebMaker 98
Comment=Drag-and-drop 90s homepage builder
Exec="$HERE/webmaker98.sh" %f
Icon=$HOME/.local/share/icons/webmaker98.png
Terminal=false
Categories=Development;WebDevelopment;Graphics;
DESK
echo "Installed! Look for 'WebMaker 98' in your applications menu."
