-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Pasting a cut into the directory the entries already live in makes yazi
-- rename them to `name_1`; refuse instead.
local in_place_names = ya.sync(function()
  if not cx.yanked.is_cut then
    return {}
  end

  local cwd = tostring(cx.active.current.cwd)
  local names = {}
  for _, file in pairs(cx.yanked) do
    local parent = file.url.parent
    if parent and tostring(parent) == cwd then
      names[#names + 1] = file.name or tostring(file.url)
    end
  end
  return names
end)

return {
  entry = function()
    local names = in_place_names()
    if #names > 0 then
      ya.notify({
        title = "Paste",
        content = string.format(
          "Not pasted: %d cut %s already in this directory.",
          #names,
          #names == 1 and "entry is" or "entries are"
        ),
        timeout = 5,
        level = "warn",
      })
      return
    end

    ya.emit("paste", {})
  end,
}
