#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

# Copy every file of each `<anchor>[+<subpath>]@seed` source in a profile to
# its live path, once: a file that already exists there is never touched, so
# the application owns it after the first install.
#
# Usage: seed-files.sh <profile-dir>

set -eu

: "${HOME:?HOME is not set}"

lib_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"
# shellcheck source=SCRIPTDIR/sh/anchor.sh
. "$lib_dir/sh/anchor.sh"

die() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

[ "$#" -eq 1 ] || die "usage: seed-files.sh <profile-dir>"
cd -- "$1"

changed=0
list_file=
cleanup() {
    if [ "$list_file" != "" ]; then
        rm -f "$list_file"
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

seed_file() {
    src=$1
    dst=$2

    if [ -e "$dst" ] || [ -L "$dst" ]; then
        return 0
    fi

    dst_parent="$(dirname "$dst")"

    if [ ! -d "$dst_parent" ]; then
        if [ -e "$dst_parent" ] || [ -L "$dst_parent" ]; then
            mv --no-clobber "$dst_parent" "${dst_parent}.backup.$(date --utc -- '+%Y%m%dT%H%M%SZ')"
        fi

        mkdir -p "$dst_parent"
    fi

    cp "$src" "$dst"
    changed=$((changed + 1))
    printf 'INFO: seeded %s\n' "$dst" >&2
}

for src_root in ./*@seed; do
    [ -d "$src_root" ] || continue
    src_root=${src_root#./}
    target_root=$(link_target "${src_root%@seed}") ||
        die "unknown @seed anchor: $src_root"

    list_file=$(mktemp)
    find "$src_root" -type f -print >"$list_file"
    while IFS= read -r src; do
        seed_file "$src" "$target_root/${src#"$src_root"/}"
    done <"$list_file"
    rm -f "$list_file"
    list_file=
done

if [ "$changed" -eq 0 ]; then
    printf 'INFO: @seed files are already present\n' >&2
fi
