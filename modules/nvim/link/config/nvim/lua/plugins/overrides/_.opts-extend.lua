-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2027 KIM Hyunjae

-- Lazy.nvim appends to a list only from the spec that declares `opts_extend`
-- onward, and it reads the files of a directory in name order. A list that
-- several files fill must be declared before all of them, or the first entries
-- are replaced.

---@type LazySpec[]
return {
  {
    [1] = "which-key.nvim",
    optional = true,
    opts_extend = { "spec", "icons.rules" },
  },
}
