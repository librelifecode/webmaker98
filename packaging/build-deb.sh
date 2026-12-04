#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
# Builds dist/webmaker98_<version>_all.deb   (run from anywhere)
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$ROOT'); import webmaker98; print(webmaker98.__version__)")"
DEBVER="$(echo "$VERSION" | sed -E 's/-(alpha|beta|rc)\.?/~\1/')"   # 1.0.0-beta.1 -> 1.0.0~beta1
PKG="$ROOT/build/webmaker98_${DEBVER}_all"
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/lib/webmaker98" "$PKG/usr/share/applications" \
         "$PKG/usr/share/doc/webmaker98" "$PKG/usr/share/mime/packages"

# program files (no caches)
cp -r "$ROOT/webmaker98" "$PKG/usr/lib/webmaker98/"
find "$PKG/usr/lib/webmaker98" -name '__pycache__' -prune -exec rm -rf {} +

cat > "$PKG/usr/bin/webmaker98" <<'SH'
#!/bin/sh
PYTHONPATH=/usr/lib/webmaker98 exec python3 -m webmaker98 "$@"
SH
chmod 755 "$PKG/usr/bin/webmaker98"

# icons, drawn by the app's own art module
python3 - "$ROOT" "$PKG" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
from PIL import Image
from webmaker98 import art
globe = art.clipart("globe")[0][0]
for size in (32, 48, 64, 128, 256):
    d = os.path.join(sys.argv[2], f"usr/share/icons/hicolor/{size}x{size}/apps")
    os.makedirs(d, exist_ok=True)
    globe.resize((size, size), Image.NEAREST if size >= 64 else Image.LANCZOS).save(os.path.join(d, "webmaker98.png"))
PY

cat > "$PKG/usr/share/applications/webmaker98.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=WebMaker 98
GenericName=Retro Web Page Builder
Comment=Drag-and-drop 90s homepage builder - no coding needed
Exec=webmaker98 %f
Icon=webmaker98
Terminal=false
Categories=Development;WebDevelopment;
MimeType=application/x-webmaker98;
Keywords=html;website;homepage;geocities;retro;90s;
DESK

cat > "$PKG/usr/share/mime/packages/webmaker98.xml" <<'MIME'
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-webmaker98">
    <comment>WebMaker 98 site</comment>
    <sub-class-of type="application/json"/>
    <glob pattern="*.wm98"/>
    <icon name="webmaker98"/>
  </mime-type>
</mime-info>
MIME

cp "$ROOT/README.md" "$PKG/usr/share/doc/webmaker98/"
cat > "$PKG/usr/share/doc/webmaker98/copyright" <<'COPY'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: webmaker98
Source: https://github.com/librelifecode/webmaker98

Files: *
Copyright: 2026 Libre Life <me@librelife.org>
License: GPL-3+
 This program is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.
 .
 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.
 .
 On Debian systems, the complete text of the GNU General Public
 License version 3 can be found in "/usr/share/common-licenses/GPL-3".
COPY

cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
python3 -m compileall -q /usr/lib/webmaker98/webmaker98 >/dev/null 2>&1 || true
POST
cat > "$PKG/DEBIAN/prerm" <<'PRE'
#!/bin/sh
set -e
rm -rf /usr/lib/webmaker98/webmaker98/__pycache__
PRE
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"

# standard permissions: dirs 755, files 644 (scripts stay 755)
find "$PKG" -type d -exec chmod 755 {} +
find "$PKG" -type f -exec chmod 644 {} +
chmod 755 "$PKG/usr/bin/webmaker98" "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"

SIZE="$(du -sk "$PKG/usr" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<CTRL
Package: webmaker98
Version: $DEBVER
Section: web
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-tk, python3-pil, python3-pil.imagetk
Recommends: zenity, xdg-utils, hunspell, hunspell-en-us | hunspell-dictionary
Installed-Size: $SIZE
Maintainer: Libre Life <me@librelife.org>
Homepage: https://github.com/librelifecode/webmaker98
Description: drag-and-drop retro 90s homepage builder
 WebMaker 98 builds old-school Web 1.0 web sites without any coding.
 Drag headings, marquees, blinking text, animated clip art, hit counters,
 88x31 badges and tiled backgrounds onto a page, then export plain HTML
 ready to upload anywhere. Includes GifCities GIF search and Texture
 Station backgrounds, layers, zoom and a personal picture library.
CTRL

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/webmaker98_${DEBVER}_all.deb"
