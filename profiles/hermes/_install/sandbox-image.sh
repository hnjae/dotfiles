#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

set -eu

script_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"
dotfiles_root="$(cd -- "$script_dir/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/log.sh
. "$dotfiles_root/lib/sh/log.sh"
# shellcheck source=SCRIPTDIR/../../../lib/sh/state.sh
. "$dotfiles_root/lib/sh/state.sh"

image=localhost/hermes-sandbox:latest
state=hermes-sandbox-image
# Sandboxes read the image's store paths from the host store, so this link must
# stay: it is their garbage-collector root.
gc_root="$dotfiles_state_dir/hermes-sandbox-image.gcroot"

for cmd in nix-build podman; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        log WARNING "$cmd is not installed; skipping the Hermes sandbox image"
        exit 0
    fi
done

mkdir -p "$dotfiles_state_dir"
stream="$(nix-build "$script_dir/sandbox-image.nix" --out-link "$gc_root")"

if state_is_current "$state" "$stream" && podman image exists "$image"; then
    log INFO "Hermes sandbox image is up to date"
    exit 0
fi

old_id="$(podman image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)"

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
trap 'exit 1' HUP INT TERM
if ! "$stream" >"$tmp_dir/image.tar" 2>"$tmp_dir/log"; then
    cat "$tmp_dir/log" >&2
    log ERR "Failed to assemble $image"
    exit 1
fi
podman load --quiet --input "$tmp_dir/image.tar" >/dev/null
state_save "$state" "$stream"
log INFO "Loaded $image"

new_id="$(podman image inspect --format '{{.Id}}' "$image")"
if [ "$old_id" != "" ] && [ "$old_id" != "$new_id" ]; then
    podman image rm "$old_id" >/dev/null 2>&1 ||
        log WARNING "The previous sandbox image $old_id is still in use; remove it later with: podman image prune"
fi
