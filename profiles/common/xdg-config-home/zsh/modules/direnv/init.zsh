# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae
# SPDX-FileCopyrightText: 2024 Eric Nielsen and contributors

if ((!$+commands[direnv])) || [[ -z ${TMUX:-} && -z ${HERDR_ENV:-} && -z ${HC_TERMINAL_ID:-} && -z ${T3CODE_THREAD_ID:-} ]]; then
    return
fi

local initfile="${0:A:h}/_direnv-hook-zsh.zsh"
local sigfile="${initfile}.sig"
local sig="${commands[direnv]:A}"

# Cache invalidation policy:
# - `-ot` catches ordinary in-place direnv updates.
# - `${commands[direnv]:A}` catches Nix upgrades because the real store path changes.

if [[
    ! -s "$initfile" ||
    "$initfile" -ot "${commands[direnv]}" ||
    ! -e "$sigfile" ||
    "$(<"$sigfile")" != "$sig" ]] \
    ; then
    "${commands[direnv]}" hook zsh >|"$initfile" || return 1
    print -r -- "$sig" >|"$sigfile"
    zcompile -UR "$initfile"
fi
source "$initfile" || return 1

if [[ -z ${NO_COLOR} && ${+DIRENV_LOG_FORMAT} -eq 0 ]] export DIRENV_LOG_FORMAT=$'\E[2mdirenv: %s\E[0m'
