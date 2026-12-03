#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Makes a release:  packaging/release.sh <version> <release-notes.md>
#
#   packaging/release.sh 1.0.1 notes.md        -> full release (reaches apt users)
#   packaging/release.sh 1.1.0-beta.1 notes.md -> pre-release (GitHub download only)
#
# It sets the version, commits it, tags it with the notes and pushes. GitHub then builds the
# .deb, publishes the release and updates the APT repository (.github/workflows/release.yml).
set -eu

VER=${1:-}
NOTES=${2:-}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"

fail() { echo "release.sh: $*" >&2; exit 1; }

[ -n "$VER" ] && [ -n "$NOTES" ] || fail "usage: packaging/release.sh <version> <release-notes.md>"
echo "$VER" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+(-(alpha|beta|rc)\.[0-9]+)?$' \
    || fail "version should look like 1.0.1 or 1.1.0-beta.1"
[ -f "$NOTES" ] || fail "no notes file: $NOTES"
[ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || fail "switch to the main branch first"
[ -z "$(git status --porcelain --untracked-files=no)" ] || fail "commit or stash your changes first"
git rev-parse -q --verify "refs/tags/v$VER" > /dev/null && fail "tag v$VER already exists"

OLD=$(python3 -c "import webmaker98; print(webmaker98.__version__)")
python3 - "$VER" "$OLD" <<'PY' || fail "version must go up (apt only upgrades to newer versions)"
import sys
def key(v):  # 1.1.0-beta.1 < 1.1.0-rc.1 < 1.1.0
    main, _, pre = v.partition("-")
    nums = [int(x) for x in main.split(".")]
    if not pre:
        return nums, (3, 0)
    kind, _, n = pre.partition(".")
    return nums, ({"alpha": 0, "beta": 1, "rc": 2}[kind], int(n or 0))
sys.exit(0 if key(sys.argv[1]) > key(sys.argv[2]) else 1)
PY

sed -i "s/^__version__ = .*/__version__ = \"$VER\"/" webmaker98/__init__.py
git commit -q -m "Version $VER" webmaker98/__init__.py
git tag -a "v$VER" --cleanup=verbatim -F "$NOTES"
git push -q origin main "v$VER"

echo "Pushed v$VER. GitHub is now building and publishing it:"
echo "  https://github.com/librelifecode/webmaker98/actions"
