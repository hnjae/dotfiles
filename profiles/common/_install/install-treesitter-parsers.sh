#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set -eu

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/state.sh
. "$dotfiles_root/lib/sh/state.sh"

# Hash the Neovim config, so a changed parser list or a new plugin version
# reruns this step while an unchanged config skips it.
current_hash="$(hash_tree "$XDG_CONFIG_HOME/nvim")"

if state_is_current install-treesitter-parsers.hash "$current_hash"; then
    echo "INFO: Treesitter parsers are up to date; skipping" >&2
    exit 0
fi

if ! command -v nvim >/dev/null 2>&1; then
    echo "INFO: neovim is not installed" >&2
    exit 0
fi

nvim --headless -c "$(
    cat <<'EOF'
lua
  local ok, plugin = pcall(function()
    return require("lazy.core.config").plugins["nvim-treesitter"]
  end)

  if not ok or not plugin or plugin.enabled == false then
    vim.cmd("qall")
    return
  end

  local opts = require("lazyvim.util").opts("nvim-treesitter")
  local seen, install = {}, {}
  for _, lang in ipairs(opts.ensure_installed or {}) do
    if not seen[lang] then
      seen[lang] = true
      install[#install + 1] = lang
    end
  end

  local TS = require("nvim-treesitter")
  require("lazyvim.util.treesitter").build(function()
    TS.install(install, { summary = true }):await(function()
      vim.cmd("qall")
    end)
  end)
EOF
)"

state_save install-treesitter-parsers.hash "$current_hash"
