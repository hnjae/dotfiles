-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- default: `<C-l>`, which redraws the screen in Claude Code and Antigravity.
maki.keymap.set({ "n", "i" }, "<M-p>", function()
  maki.ui.action("model_picker")
end, { desc = "Model picker" }
)

maki.keymap.set({ "n", "i" }, "<C-l>", function() end, { desc = "Disabled" })
