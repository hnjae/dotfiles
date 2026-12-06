-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

local other_dir_steps = ya.sync(function()
  local folder = cx.active.current
  local steps = {}

  for i = 1, #folder.files do
    local file = folder.files[i]
    if file.cha.is_dir and i - 1 ~= folder.cursor then
      steps[#steps + 1] = i - 1 - folder.cursor
    end
  end

  return steps
end)

return {
  entry = function()
    local steps = other_dir_steps()
    if #steps == 0 then
      return ya.notify({
        title = "Random directory",
        content = "No other directory to jump to",
        level = "warn",
        timeout = 2,
      })
    end

    ya.emit("arrow", { steps[math.random(#steps)] })
  end,
}
