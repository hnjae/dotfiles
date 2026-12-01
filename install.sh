#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set -eu

XDG_STATE_HOME="${XDG_STATE_HOME:-${HOME}/.local/state}"
script_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)" >/dev/null 2>&1

# shellcheck source=SCRIPTDIR/lib/sh/log.sh
. "${script_dir}/lib/sh/log.sh"

check_cond() {
    if ! command -v python3 >/dev/null 2>&1; then
        log ERR "python3 is not installed on your system"
        exit 1
    fi
}

get_dotbot() {
    _dotbot_dir="lib/dotbot"
    _dotbot_bin="bin/dotbot"
    _dotbot_bin_abs="${script_dir}/${_dotbot_dir}/${_dotbot_bin}"

    if [ ! -x "$_dotbot_bin_abs" ]; then
        log "INFO" "dotbot module not found, initializing submodules"

        # submodule reset & clean
        git submodule foreach --recursive 'git reset --hard && git clean -fd'
        git submodule sync --quiet --recursive  # URL Update
        git submodule update --init --recursive # 실제 코드 가져오기
    fi

    printf '%s' "$_dotbot_bin_abs"
}

install_profile() {
    _profile="$1"
    _configfile="install.conf.yaml"
    _profile_dir="$script_dir/profiles/$_profile"

    log INFO "Running dotbot with profile: $_profile"
    "$dotbot_cmd" --base-directory "$_profile_dir" --config-file "${_profile_dir}/${_configfile}"
}

main() {
    check_cond

    cd "$script_dir"

    dotbot_cmd="$(get_dotbot)"
    _hostname="$(uname --nodename)"

    install_profile "common"

    case "$_hostname" in
    hemera | nyx)
        install_profile "desktop"

        # Install others:
        install_profile "desktop-linux"
        install_profile "desktop-kde"

        git update-index --skip-worktree "profiles/desktop-kde/xdg-config-home/kactivitymanagerdrc" 2>/dev/null || true
        git update-index --skip-worktree 'profiles/desktop-kde/xdg-config-home/fcitx5/profile' 2>/dev/null || true
        git update-index --skip-worktree 'profiles/desktop-kde/xdg-config-home/fcitx5/conf/hangul.conf' 2>/dev/null || true
        ;;
    esac
}

main "${@}"
