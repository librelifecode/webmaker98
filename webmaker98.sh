#!/bin/sh
# Launch WebMaker 98
cd "$(dirname "$(readlink -f "$0")")" && exec python3 -m webmaker98 "$@"
