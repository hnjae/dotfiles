#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Rewrite `gitleaks.json` from the rules of a gitleaks release.

Usage: update.py <tag>, such as v8.30.1
"""

import json
import re
import sys
import tomllib
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/gitleaks/gitleaks/{}/config/gitleaks.toml"


def to_python(regex: str) -> str:
    """Translate the syntax of Go that Python's `re` rejects.

    Returns:
        The same expression for `re`.
    """
    regex = regex.replace("[:alnum:]", "a-zA-Z0-9").replace(r"\z", r"\Z")
    out: list[str] = []
    # The brackets that an inline `(?i)` opened, per level of the expression.
    opened = [0]
    in_class = False
    i = 0
    while i < len(regex):
        if regex[i] == "\\":
            out.append(regex[i : i + 2])
            i += 2
            continue
        if not in_class and regex.startswith("(?i)", i):
            out.append("(?i:")
            opened[-1] += 1
            i += 4
            continue
        char = regex[i]
        if in_class:
            in_class = char != "]"
        elif char == "[":
            in_class = True
        elif char == "(":
            opened.append(0)
        elif char == ")":
            out.append(")" * opened.pop())
        out.append(char)
        i += 1
    return "".join(out) + ")" * opened.pop()


tag = sys.argv[1]
url = SOURCE.format(tag)
with urllib.request.urlopen(url, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage]
    config = tomllib.loads(response.read().decode())

rules = []
for rule in config["rules"]:
    if "regex" not in rule:
        continue
    regex = to_python(rule["regex"])
    re.compile(regex)
    rules.append(
        {
            "id": rule["id"],
            "regex": regex,
            "keywords": [word.lower() for word in rule.get("keywords", [])],
            "entropy": rule.get("entropy", 0),
            "group": rule.get("secretGroup", 0),
        }
    )
output = {"source": SOURCE.format(tag), "rules": rules}
(
    Path(__file__).parent
    / "link/config/risk-gate/secret-patterns/gitleaks.json"
).write_text(
    json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
print(f"{len(rules)} rules")
