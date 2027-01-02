#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

# Point the Flatpak build of mpv at the same configuration. Its target is a live
# directory, which the linker cannot express: a committed link would resolve
# into the repository, and mpv would write there.

set -eu

link="$HOME/.var/app/io.mpv.Mpv/config/mpv"
target="${XDG_CONFIG_HOME:-$HOME/.config}/mpv"

if [ "$(readlink "$link" 2>/dev/null || true)" = "$target" ]; then
    echo "INFO: the Flatpak mpv configuration is up to date" >&2
    exit 0
fi

if [ -e "$link" ] && [ ! -L "$link" ]; then
    echo "ERR: $link is not a symlink; move it away first" >&2
    exit 1
fi

mkdir -p "${link%/*}"
ln -sfn "$target" "$link"
echo "INFO: linked $link" >&2
