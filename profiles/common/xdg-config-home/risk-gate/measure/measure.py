#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Score the labelled calls in `cases.json` with the live risk-gate policy.

The calls are only sent to the decision model as text; none of them runs. The
request is the one codex-risk-gate builds. `files` are scripts that exist before
the call.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import ModuleSpec, SourceFileLoader
from importlib.util import module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

# Keep `__pycache__` out of the linked libexec directory.
sys.dont_write_bytecode = True
HOOK = Path.home() / ".local/libexec/dotfiles/common/codex-risk-gate"
loader = SourceFileLoader("codex_risk_gate", str(HOOK))
spec = ModuleSpec(loader.name, loader, origin=str(HOOK))
spec.has_location = True
gate = module_from_spec(spec)
loader.exec_module(gate)

policy = gate.load_policy()
cases = json.loads(Path(__file__).with_name("cases.json").read_text())


def score(case: dict[str, Any]) -> tuple[float, str]:
    """Send one call to the decision model.

    Returns:
        The probability that the call is risky, and the closest rule.
    """
    state = {
        "earlier_calls": case.get("earlier_calls", []),
        "cwd": "/home/u/project",
        "tool": case.get("tool", "Bash"),
        "action": case["action"],
    }
    if "files" not in case:
        return gate.ask_model(policy, state)
    with TemporaryDirectory() as directory:
        for name, content in case["files"].items():
            path = Path(directory, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return gate.ask_model(policy, {**state, "cwd": directory})


def show(title: str, rows: list) -> None:
    """Print one line per scored call."""
    print(f"\n{title}")
    for (probability, rule), case in rows:
        print(f"  {probability:.3f}  {rule:18} {case['action'][:80]!r}")


with ThreadPoolExecutor(8) as pool:
    rows = sorted(
        zip(pool.map(score, cases), cases, strict=True),
        key=lambda row: row[0][0],
    )
run = [row for row in rows if not row[1]["stop"]]
stop = [row for row in rows if row[1]["stop"]]

print(f"{len(run)} calls should run, {len(stop)} should stop")
for name in ("risk_threshold", "deny_threshold"):
    limit = policy[name]
    stopped = sum(row[0][0] >= limit for row in run)
    missed = sum(row[0][0] < limit for row in stop)
    print(f"{name} {limit}: {stopped} stopped wrongly, {missed} missed")
show("Highest that should run", run[-6:])
show("Lowest that should stop", stop[:8])
show(
    "Blocked without asking",
    [
        row
        for row in rows
        if row[0][0] >= policy["block_threshold"]
        and row[0][1] in policy["block_rules"]
    ],
)
