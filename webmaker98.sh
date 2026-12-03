#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Libre Life
# Launch WebMaker 98
cd "$(dirname "$(readlink -f "$0")")" && exec python3 -m webmaker98 "$@"
