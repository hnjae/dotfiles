#!/bin/sh
# Managed by Ansible.

# Usage: hermes-sandbox-image.sh <image.nix>
# Run by hermes-sandbox-image.service, which provides STATE_DIRECTORY.

set -eu

nix_file="$1"
image=localhost/hermes-sandbox:latest
# Sandboxes read the image's store paths from the host store, so this link must
# stay: it is their garbage-collector root.
gc_root="$STATE_DIRECTORY/sandbox-image.gcroot"
# Written only after a successful load, so a failed load is retried next run.
loaded_file="$STATE_DIRECTORY/sandbox-image.loaded"

stream="$(nix-build "$nix_file" --out-link "$gc_root")"

if [ -f "$loaded_file" ] && [ "$(cat "$loaded_file")" = "$stream" ] &&
    podman image exists "$image"; then
    echo "Hermes sandbox image is up to date"
    exit 0
fi

old_id="$(podman image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)"

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
trap 'exit 1' HUP INT TERM
"$stream" >"$tmp_dir/image.tar"
podman load --quiet --input "$tmp_dir/image.tar" >/dev/null
printf '%s\n' "$stream" >"$loaded_file"
echo "Loaded $image from $stream"

new_id="$(podman image inspect --format '{{.Id}}' "$image")"
if [ "$old_id" != "" ] && [ "$old_id" != "$new_id" ]; then
    podman image rm "$old_id" >/dev/null 2>&1 ||
        echo "The previous sandbox image $old_id is still in use; remove it later with: podman image prune" >&2
fi
