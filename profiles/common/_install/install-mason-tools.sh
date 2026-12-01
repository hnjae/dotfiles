#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set -eu

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/log.sh
. "$dotfiles_root/lib/sh/log.sh"
# shellcheck source=SCRIPTDIR/../../../lib/sh/state.sh
. "$dotfiles_root/lib/sh/state.sh"

main() {
    XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"

    # Hash the Neovim config, so a changed tool list or a new plugin version
    # reruns this step while an unchanged config skips it.
    current_hash="$(hash_tree "$XDG_CONFIG_HOME/nvim")"

    if state_is_current install-mason-tools.hash "$current_hash"; then
        log "INFO" "Mason tools are up to date; skipping"
        exit 0
    fi

    if ! command -v nvim >/dev/null 2>&1; then
        log "NOTICE" "neovim is not installed"
        exit 0
    fi

    log "INFO" "Installing Mason tools"

    nvim --headless -c "$(
        cat <<'EOF'
lua
  local ok, plugin = pcall(function()
    return require("lazy.core.config").plugins["mason.nvim"]
  end)

  if not ok or not plugin or plugin.enabled == false then
    vim.cmd("qall")
    return
  end

  local opts = require("lazyvim.util").opts("mason.nvim")
  require("utils.mason").filter_ensure_installed(opts)
  vim.opt.rtp:prepend(plugin.dir)
  require("mason").setup(opts)
  require("mason.api.command").MasonInstall(opts.ensure_installed or {}, {
    quiet = true,
  })

  vim.cmd("qall")
EOF
    )"

    state_save install-mason-tools.hash "$current_hash"
}

main
