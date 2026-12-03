#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
#
# Builds dist/WebMaker98-<version>-macOS.zip containing "WebMaker 98.app".
# Runs on Linux or macOS: the app is a plain bundle around the Python source, started by
# packaging/mac-launcher.sh, which finds Python on the Mac (and fetches Pillow if needed).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$ROOT'); import webmaker98; print(webmaker98.__version__)")"
BUILD="$ROOT/build/mac"
APP="$BUILD/WebMaker 98.app"
rm -rf "$BUILD"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cp -r "$ROOT/webmaker98" "$APP/Contents/Resources/"
find "$APP/Contents/Resources" -name '__pycache__' -prune -exec rm -rf {} +
cp "$ROOT/LICENSE" "$ROOT/README.md" "$APP/Contents/Resources/"
cp "$ROOT/packaging/mac-launcher.sh" "$APP/Contents/MacOS/WebMaker98"

python3 - "$ROOT" "$APP" "$VERSION" <<'PY'
import os, plistlib, sys
sys.path.insert(0, sys.argv[1])
from PIL import Image
from webmaker98 import art
app, version = sys.argv[2], sys.argv[3]
icon = art.clipart("globe")[0][0].resize((1024, 1024), Image.NEAREST)
icon.save(os.path.join(app, "Contents/Resources/webmaker98.icns"))
icon.resize((512, 512), Image.NEAREST).save(os.path.join(app, "Contents/Resources/wm98doc.icns"))
short = version.split("-")[0]
with open(os.path.join(app, "Contents/Info.plist"), "wb") as fh:
    plistlib.dump({
        "CFBundleName": "WebMaker 98",
        "CFBundleDisplayName": "WebMaker 98",
        "CFBundleIdentifier": "org.librelife.webmaker98",
        "CFBundleExecutable": "WebMaker98",
        "CFBundleIconFile": "webmaker98",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": short,
        "CFBundleVersion": version,
        "CFBundleInfoDictionaryVersion": "6.0",
        "LSMinimumSystemVersion": "11.0",
        "LSApplicationCategoryType": "public.app-category.developer-tools",
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "Copyright (C) 2026 Libre Life. Free software under the GNU GPL v3 or later.",
        "CFBundleDocumentTypes": [{
            "CFBundleTypeName": "WebMaker 98 site",
            "CFBundleTypeRole": "Editor",
            "CFBundleTypeExtensions": ["wm98"],
            "CFBundleTypeIconFile": "wm98doc",
            "LSHandlerRank": "Owner",
        }],
    }, fh)
PY

# standard permissions; zip with Python so the launcher keeps its "executable" flag
find "$APP" -type d -exec chmod 755 {} +
find "$APP" -type f -exec chmod 644 {} +
chmod 755 "$APP/Contents/MacOS/WebMaker98"
mkdir -p "$ROOT/dist"
OUT="$ROOT/dist/WebMaker98-$VERSION-macOS.zip"
python3 - "$BUILD" "$OUT" <<'PY'
import os, sys, zipfile
base, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(base):
        dirs.sort()
        for name in sorted(dirs) + sorted(files):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, base)
            info = zipfile.ZipInfo(rel + ("/" if os.path.isdir(full) else ""))
            info.create_system = 3  # Unix, so permissions are kept
            info.external_attr = (os.stat(full).st_mode & 0xFFFF) << 16
            if os.path.isdir(full):
                info.external_attr |= 0x10
                z.writestr(info, b"")
            else:
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(full, "rb") as fh:
                    z.writestr(info, fh.read())
print("built", out)
PY
