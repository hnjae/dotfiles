-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

local scroll = require("maki.scroll")

-- Scroll the transcript one line without leaving the input.
maki.keymap.set({ "n", "i" }, "<C-M-e>", function()
  scroll(1)
end, { desc = "Scroll down one line" }
)

maki.keymap.set({ "n", "i" }, "<C-M-y>", function()
  scroll(-1)
end, { desc = "Scroll up one line" }
)

maki.keymap.set({ "n", "i" }, "<C-Home>", function()
  maki.fn.winrestview({ topline = 1 })
end, { desc = "Scroll to top" }
)

-- Maki clamps the target to the last line.
maki.keymap.set({ "n", "i" }, "<C-End>", function()
  scroll(1000000)
end, { desc = "Scroll to bottom" }
)
