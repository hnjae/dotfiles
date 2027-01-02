-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- cli.lua is pure, so this runs without maki:
--   luajit tests/semble_spec.lua

local here = (arg[0]:match("^(.*)/[^/]*$") or ".")
local C = dofile(here .. "/../link/config/maki/lua/plugins/semble/cli.lua")

local h = dofile(here .. "/harness.lua")
local case, eq, truthy, missing, match = h.case, h.eq, h.truthy, h.missing, h.match

local ROOT = "/home/me/project"

local function has(argv, value)
  for _, v in ipairs(argv) do
    if v == value then
      return true
    end
  end
  return false
end

case("a search puts its positional arguments before the options", function()
  local argv = C.search_argv({ query = "where is x handled" }, ROOT)
  truthy(argv)
  eq(argv[1], "semble")
  eq(argv[2], "search")
  eq(argv[3], "where is x handled")
  eq(argv[4], ROOT)
  eq(has(argv, "--content=code"), true)
  eq(has(argv, "-k") and has(argv, "5"), true)
  eq(has(argv, "--max-snippet-lines") and has(argv, "10"), true)
  eq(has(argv, "--format=json"), true)
end)

case("search options reach the command and content stays one value", function()
  local argv = C.search_argv({
    query = "timeout",
    content = "docs",
    top_k = 2,
    max_snippet_lines = 0,
  }, ROOT)
  eq(has(argv, "--content=docs"), true)
  eq(has(argv, "--content"), false)
  eq(has(argv, "2"), true)
  eq(has(argv, "0"), true)
end)

case("search input the command would misread is refused", function()
  missing(C.search_argv({}, ROOT))
  missing(C.search_argv({ query = "  " }, ROOT))
  missing(C.search_argv({ query = "--help" }, ROOT))
  missing(C.search_argv({ query = "x", content = "prose" }, ROOT))
  missing(C.search_argv({ query = "x", top_k = 0 }, ROOT))
  missing(C.search_argv({ query = "x", top_k = 1.5 }, ROOT))
  missing(C.search_argv({ query = "x", max_snippet_lines = -1 }, ROOT))
  truthy(C.search_argv({ query = "x", max_snippet_lines = 0 }, ROOT))
end)

case("a related search names the file relative to the root", function()
  local argv = C.related_argv({ line = 12 }, "src/lib/a.py", ROOT)
  truthy(argv)
  eq(argv[2], "find-related")
  eq(argv[3], "src/lib/a.py")
  eq(argv[4], "12")
  eq(argv[5], ROOT)
  missing(C.related_argv({ line = 0 }, "src/lib/a.py", ROOT))
  missing(C.related_argv({ line = "12" }, "src/lib/a.py", ROOT))
end)

case("a file is passed to find-related only as a path under the root", function()
  eq(C.relative(ROOT .. "/src/lib/a.py", ROOT), "src/lib/a.py")
  eq(C.relative(ROOT .. "/src/lib/a.py", ROOT .. "/"), "src/lib/a.py")
  missing(C.relative("/home/me/other/a.py", ROOT))
  missing(C.relative(ROOT, ROOT))
end)

case("results are printed with absolute paths, a range and a score", function()
  local text = C.render({
    {
      file_path = "src/a.py",
      start_line = 10,
      end_line = 14,
      score = 0.0235,
      content = "def a():\n    return 1\n\n",
    },
    { file_path = "/elsewhere/b.rs", start_line = 3, end_line = 3, score = 0.01, content = "" },
  }, ROOT)
  eq(
    text,
    ROOT
      .. "/src/a.py:10-14  (score 0.024)\ndef a():\n    return 1\n\n/elsewhere/b.rs:3-3  (score 0.010)"
  )
  eq(C.render({}, ROOT), "No results.")
end)

case("a result without a file path is an error", function()
  local text, err = C.render({ { start_line = 1 } }, ROOT)
  missing(text, err)
  match(err, "file path")
end)

h.report()
