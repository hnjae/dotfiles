-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- `<S-Up>`/`<S-Down>` walk the effort ladder one level at a time. The stock
-- `/thinking` picker owns that walk, including skipping a level the model sends
-- as another row. Maki 0.8.0 made a builtin plugin's modules private, so the
-- walk is repeated here against `maki.model.get()`/`set()`.

local MODES = { off = true, adaptive = true }
local UNSUPPORTED = "Thinking requires a model that supports it"

local function sent(option)
  return option.sends or option.name
end

local function next_level(model, delta)
  local levels = {}
  for _, option in ipairs(model.thinking_options) do
    if not MODES[option.name] then
      levels[#levels + 1] = option
    end
  end
  for i, option in ipairs(levels) do
    if option.name == model.thinking_shown then
      local target = i + delta
      while levels[target] and sent(levels[target]) == sent(option) do
        target = target + delta
      end
      return levels[target] and levels[target].name
    end
  end
end

local function step(delta)
  local model, err = maki.model.get()
  if err then
    maki.ui.flash(err)
    return
  end
  if #model.thinking_options == 0 then
    maki.ui.flash(UNSUPPORTED)
    return
  end
  local value = next_level(model, delta)
  if value then
    local updated, set_err = maki.model.set({ thinking = value })
    maki.ui.flash(set_err or ("Thinking: " .. updated.thinking_shown))
  else
    maki.ui.flash("Thinking: " .. model.thinking_shown)
  end
end

maki.keymap.set({ "n", "i" }, "<S-Up>", function()
  step(1)
end, { desc = "More thinking" }
)
maki.keymap.set({ "n", "i" }, "<S-Down>", function()
  step(-1)
end, { desc = "Less thinking" }
)
