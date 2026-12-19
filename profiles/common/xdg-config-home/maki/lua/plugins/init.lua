-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- require("plugins.mode_thinking")
-- require("plugins.goal")
require("plugins.skill")
-- Before the guards: layers registered later run first, and this one must see
-- the model's own command before it prefixes a `source` line.
require("plugins.direnv")
require("plugins.guard")
require("plugins.program_status")
require("plugins.semble")
require("plugins.ast_grep_outline")
require("plugins.wakelock")
require("plugins.litellm")
