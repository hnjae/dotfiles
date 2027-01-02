#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set -eu

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/state.sh
. "$dotfiles_root/lib/sh/state.sh"

if ! command -v nvim >/dev/null 2>&1; then
    echo "INFO: neovim is not installed" >&2
    exit 0
fi

lockfile="$XDG_CONFIG_HOME/nvim/lazy-lock.json"
lazy_dir="$XDG_DATA_HOME/nvim/lazy"

current_hash=""
if [ -f "$lockfile" ]; then
    current_hash="$(hash_file "$lockfile")"
else
    echo "INFO: lazy-lock.json is missing; running lazy restore" >&2
fi

if [ "${DOTFILES_FORCE_NVIM_RESTORE:-0}" != "1" ] &&
    [ "$current_hash" != "" ] &&
    [ -d "$lazy_dir" ] &&
    state_is_current nvim-lazy-lock.hash "$current_hash"; then
    echo "INFO: lazy-lock.json is unchanged; skipping lazy restore" >&2
    exit 0
fi

echo "INFO: Restore plugin status to lazy-lock.json" >&2

nvim --headless -c "$(
    cat <<'EOF'
lua
  vim.api.nvim_create_autocmd("VimEnter", {
    once = true,
    callback = function ()
      require("lazy").restore({wait=true, concurrency=4})
      vim.cmd("qall")
    end,
  })
EOF
)"

if [ -f "$lockfile" ]; then
    state_save nvim-lazy-lock.hash "$(hash_file "$lockfile")"
fi
