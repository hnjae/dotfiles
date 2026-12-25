-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Guard layers. Layers registered later run first, so keep this order.
require("plugins.guard.cc_safety_net")
require("plugins.guard.secrets")
-- After guard.secrets: it calls `prev` first, so the hard path blocks stay in
-- front of the ssh prompt.
require("plugins.guard.ssh")
-- require("plugins.guard.build")
-- Last, so it runs first: it calls `prev` first, and spends a review only on
-- what the guards above let through.
require("plugins.guard.auto_review")
