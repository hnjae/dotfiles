-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- cmd.lua is pure, so this runs without maki:
--   luajit tests/ast_grep_outline_spec.lua

local here = (arg[0]:match("^(.*)/[^/]*$") or ".")
local C = dofile(here .. "/../link/config/maki/lua/plugins/ast_grep_outline/cmd.lua")

local h = dofile(here .. "/harness.lua")
local case, eq, truthy, missing = h.case, h.eq, h.truthy, h.missing

local function flags(argv, flag)
  for i, v in ipairs(argv) do
    if v == flag then
      return argv[i + 1]
    end
  end
  return nil
end

case("paths come last and auto selects no flag", function()
  local argv = C.build_argv({ paths = { "a.rs", "src" } })
  truthy(argv)
  eq(argv[1], "ast-grep")
  eq(argv[2], "outline")
  eq(flags(argv, "--color"), "never")
  eq(flags(argv, "--items"), nil)
  eq(flags(argv, "--view"), nil)
  eq(argv[#argv - 1], "a.rs")
  eq(argv[#argv], "src")
end)

case("options map to one flag each and paths stay verbatim", function()
  local argv = C.build_argv({
    paths = { "dir with space/a.rs" },
    items = "exports",
    view = "expanded",
    types = { "class", "enum" },
    match = "^new$",
    pub_members = true,
    lang = "rust",
  })
  eq(flags(argv, "--items"), "exports")
  eq(flags(argv, "--view"), "expanded")
  eq(flags(argv, "--type"), "class,enum")
  eq(flags(argv, "--match"), "^new$")
  eq(flags(argv, "--lang"), "rust")
  local has_pub = false
  for _, v in ipairs(argv) do
    has_pub = has_pub or v == "--pub-members"
  end
  truthy(has_pub)
  eq(argv[#argv], "dir with space/a.rs")
end)

case("input that ast-grep would misread is refused before it starts", function()
  missing(C.build_argv({ paths = {} }))
  missing(C.build_argv({ paths = "src" }))
  missing(C.build_argv({ paths = { "" } }))
  missing(C.build_argv({ paths = { "a", "-rf" } }))
  missing(C.build_argv({ paths = { "a" }, items = "bogus" }))
  missing(C.build_argv({ paths = { "a" }, view = "bogus" }))
  missing(C.build_argv({ paths = { "a" }, types = { "" } }))
  local empty_types = C.build_argv({ paths = { "a" }, items = "auto", view = "auto", types = {} })
  truthy(empty_types)
  eq(flags(empty_types, "--type"), nil)
end)

case("a failed exit and stderr both surface as an error", function()
  local out, is_error = C.render({ exit_code = 2, stdout = "", stderr = "bad path\n" })
  eq(is_error, true)
  eq(out, "error: ast-grep outline exited with status 2: bad path")
  local out2, is_error2 = C.render({ exit_code = 0, stdout = "", stderr = "Error: x\n" })
  eq(is_error2, true)
  eq(out2, "error: Error: x")
end)

case("success passes stdout through and marks a cut", function()
  local out, is_error = C.render({ exit_code = 0, stdout = "a.rs\n  1: fn a()", stderr = "" })
  eq(is_error, false)
  eq(out, "a.rs\n  1: fn a()")
  local cut = C.render({ exit_code = 0, stdout = "a", stderr = "", truncated = true })
  truthy(cut:find("output truncated", 1, true))
end)

h.report()
