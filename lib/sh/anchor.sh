# shellcheck shell=sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

# Resolve a profile link source name (`<anchor>[+<subpath>]`, without the
# `@<mode>` suffix) to its live path. Anchors resolve to the fixed defaults
# used by install.conf.yaml; the dotfiles repository does not honor XDG
# environment overrides.

# anchor_root <anchor>
anchor_root() {
    case "$1" in
    home) printf '%s\n' "$HOME" ;;
    xdg-config-home) printf '%s\n' "$HOME/.config" ;;
    xdg-data-home) printf '%s\n' "$HOME/.local/share" ;;
    xdg-bin-home) printf '%s\n' "$HOME/.local/bin" ;;
    *) return 1 ;;
    esac
}

# link_target <name>: `home+.omp+agent` → `$HOME/.omp/agent`. Fails on an
# unknown anchor.
link_target() {
    _anchor=${1%%+*}
    _root=$(anchor_root "$_anchor") || return 1
    _subpath=${1#"$_anchor"}
    _subpath=${_subpath#+}
    if [ "$_subpath" = "" ]; then
        printf '%s\n' "$_root"
        return 0
    fi
    printf '%s/%s\n' "$_root" "$(printf '%s' "$_subpath" | tr '+' '/')"
}
