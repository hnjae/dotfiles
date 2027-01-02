#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

set -eu

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/log.sh
. "$dotfiles_root/lib/sh/log.sh"

unit=1password-agent.socket
link="$HOME/.local/libexec/dotfiles/1password/npiperelay.exe"

if [ "${WSL_DISTRO_NAME:-}" = "" ]; then
    log INFO "Not running in WSL; skipping"
    exit 0
fi

# cmd.exe warns about UNC paths when started from a Linux directory.
local_app_data=$(cd /mnt/c && cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null | tr -d '\r')
target="$(wslpath -u "$local_app_data")/Microsoft/WinGet/Links/npiperelay.exe"

if [ ! -e "$target" ]; then
    log ERR "npiperelay.exe not found at $target; install it on Windows with: winget install albertony.npiperelay"
    exit 1
fi

changed=0

if [ "$(readlink "$link" 2>/dev/null || true)" != "$target" ]; then
    mkdir --parents "$(dirname "$link")"
    ln --symbolic --force "$target" "$link"
    log INFO "Linked $link -> $target"
    changed=1
fi

if [ "$(systemctl --user show --property=NeedDaemonReload --value "$unit")" = "yes" ]; then
    systemctl --user daemon-reload
    log INFO "Reloaded the systemd user manager"
    changed=1
fi

if ! systemctl --user is-enabled --quiet "$unit"; then
    systemctl --user enable --now "$unit"
    log INFO "Enabled $unit"
    changed=1
fi

if [ "$changed" = 0 ]; then
    log INFO "1Password agent bridge is up to date"
fi
