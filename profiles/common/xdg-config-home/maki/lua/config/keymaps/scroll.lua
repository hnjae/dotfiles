-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

local scroll = require("maki.scroll")

-- Scroll the transcript one line without leaving the input.
maki.keymap.set({ "n", "i" }, "<C-e>", function()
  scroll(1)
end, { desc = "Scroll down one line" })

maki.keymap.set({ "n", "i" }, "<C-y>", function()
  scroll(-1)
end, { desc = "Scroll up one line" })
