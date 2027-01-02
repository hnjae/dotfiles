#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set -eu

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/state.sh
. "$dotfiles_root/lib/sh/state.sh"

grammar_dir="$dotfiles_root/modules/navi/tree-sitter"

# Hash the Neovim config and the navi grammar, so a changed parser list, a new
# plugin version, or a changed grammar reruns this step while an unchanged
# config skips it. Build products stay out of the hash.
config_hash="$(hash_tree "$XDG_CONFIG_HOME/nvim")"
grammar_hash="$(hash_tree "$grammar_dir" ! -name parser.so)"
current_hash="$(printf '%s\n%s\n' "$config_hash" "$grammar_hash" | hash_stdin)"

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
  local seen, normal, forced = {}, {}, {}
  for _, lang in ipairs(opts.ensure_installed or {}) do
    if not seen[lang] then
      seen[lang] = true
      if lang == "navi" then
        forced[#forced + 1] = lang
      else
        normal[#normal + 1] = lang
      end
    end
  end

  local TS = require("nvim-treesitter")
  require("lazyvim.util.treesitter").build(function()
    local batches = {}
    if #normal > 0 then
      batches[#batches + 1] = { langs = normal, opts = { summary = true } }
    end
    if #forced > 0 then
      batches[#batches + 1] = { langs = forced, opts = { summary = true, force = true } }
    end
    local function install_next()
      local batch = table.remove(batches, 1)
      if not batch then
        vim.cmd("qall")
        return
      end
      TS.install(batch.langs, batch.opts):await(function()
        install_next()
      end)
    end
    install_next()
  end)
EOF
)"

state_save install-treesitter-parsers.hash "$current_hash"
