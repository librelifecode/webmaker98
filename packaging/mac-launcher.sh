#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
#
# Starts WebMaker 98 from inside "WebMaker 98.app" (installed as Contents/MacOS/WebMaker98).
# Finds a Python 3 with Tk 8.6 on this Mac. If Pillow (the picture library) is missing, it
# offers to download it once into ~/Library/Application Support/WebMaker98.

APP_RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
SUPPORT="$HOME/Library/Application Support/WebMaker98"
VENV="$SUPPORT/python"
LOG="$SUPPORT/launcher.log"
mkdir -p "$SUPPORT"

alert() {  # alert "message" ["Button to open python.org"]
    if [ -n "$2" ]; then
        osascript -e "button returned of (display dialog \"$1\" buttons {\"Cancel\", \"$2\"} default button 2 with title \"WebMaker 98\" with icon caution)" 2>/dev/null
    else
        osascript -e "display dialog \"$1\" buttons {\"OK\"} default button 1 with title \"WebMaker 98\" with icon caution" >/dev/null 2>&1
    fi
}

has_tk() { "$1" -c "import sys, tkinter; sys.exit(0 if tkinter.TkVersion >= 8.6 else 1)" >/dev/null 2>&1; }
has_pil() { "$1" -c "import PIL.ImageTk" >/dev/null 2>&1; }

# 1. a Python we've already set up, then python.org, Homebrew, MacPorts. (Apple's own
#    /usr/bin/python3 is skipped on purpose: its Tk is old and broken for this app.)
PY=""
for cand in "$VENV/bin/python3" \
            $(ls -1d /Library/Frameworks/Python.framework/Versions/3.*/bin/python3 2>/dev/null | sort -rV) \
            /opt/homebrew/bin/python3 /usr/local/bin/python3 /opt/local/bin/python3; do
    if [ -x "$cand" ] && has_tk "$cand"; then PY="$cand"; break; fi
done

if [ -z "$PY" ]; then
    if [ "$(alert "WebMaker 98 needs Python 3 for macOS (free, from python.org).\n\nInstall it, then open WebMaker 98 again." "Open python.org")" = "Open python.org" ]; then
        open "https://www.python.org/downloads/macos/"
    fi
    exit 1
fi

# 2. Pillow
if ! has_pil "$PY"; then
    if [ "$(alert "WebMaker 98 needs to download one free picture library (Pillow) the first time it runs. This takes about a minute.\n\nDownload it now?" "Download")" != "Download" ]; then
        exit 1
    fi
    {
        echo "=== $(date) setting up with $PY"
        "$PY" -m venv "$VENV" && "$VENV/bin/python3" -m pip install --upgrade pip pillow
    } >>"$LOG" 2>&1
    if [ -x "$VENV/bin/python3" ] && has_pil "$VENV/bin/python3"; then
        PY="$VENV/bin/python3"
    else
        alert "Sorry, Pillow could not be downloaded. Are you online?\n\nDetails are in:\n$LOG"
        exit 1
    fi
fi

export PYTHONPATH="$APP_RES${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" -m webmaker98 "$@"
