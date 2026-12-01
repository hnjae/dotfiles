#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set -eu

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"

config_dir="$XDG_CONFIG_HOME/yazi"
package_file="$config_dir/package.toml"

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/state.sh
. "$dotfiles_root/lib/sh/state.sh"

# Resolve the plugin directory yazi deploys for each `use = "owner/repo[:name]"`
# entry: the part after the colon, or the repository name, suffixed with `.yazi`.
plugin_names() {
    sed -n 's/^[[:space:]]*use[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$package_file" |
        while IFS= read -r id; do
            name="${id##*:}"
            name="${name##*/}"
            printf '%s.yazi\n' "$name"
        done
}

# `ya pkg install` deletes every plugin directory it does not manage, which
# includes the tracked local-*.yazi plugins, and rewrites package.toml. Install
# in a scratch config directory instead, then deploy only the managed plugins.
install_into_scratch() {
    scratch_dir="$(mktemp -d)"
    trap 'rm -rf "$scratch_dir"' EXIT

    mkdir -p "$scratch_dir/cache"
    cp "$package_file" "$scratch_dir/package.toml"
    (cd "$scratch_dir" &&
        YAZI_CONFIG_HOME="$scratch_dir" XDG_CACHE_HOME="$scratch_dir/cache" ya pkg install)

    mkdir -p "$config_dir/plugins"
    plugin_names | while IFS= read -r name; do
        rm -rf "${config_dir:?}/plugins/$name"
        cp -R "$scratch_dir/plugins/$name" "$config_dir/plugins/$name"
    done
}

if ! command -v ya >/dev/null 2>&1; then
    echo "INFO: ya is not installed" >&2
    exit 0
fi

if [ ! -f "$package_file" ]; then
    echo "INFO: $package_file is missing; skipping" >&2
    exit 0
fi

missing="$(
    plugin_names | while IFS= read -r name; do
        if [ ! -d "$config_dir/plugins/$name" ]; then
            printf ' %s' "$name"
        fi
    done
)"

current_hash="$(hash_file "$package_file")"

if [ "$missing" = "" ] &&
    state_is_current yazi-package.hash "$current_hash"; then
    echo "INFO: yazi plugins are unchanged; skipping" >&2
    exit 0
fi

if [ "$missing" != "" ]; then
    echo "INFO: yazi plugins are missing:$missing" >&2
fi

echo "INFO: Installing yazi plugins" >&2

install_into_scratch

state_save yazi-package.hash "$current_hash"
