#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Score the labelled calls in `cases.json` with the live risk-gate policy.

The calls are only sent to the decision model as text; none of them runs. The
request is the one codex-risk-gate builds. `files` are scripts that exist before
the call.

Without an argument, the model is the one in `policy.json`, an alias of the proxy
that can fall back to another model. With the name of an OpenRouter model, the
calls go straight to it, without retention of the data; `OPENROUTER_KEY_FILE`
then names a file that holds the key.
"""

import json
import os
import sys
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import ModuleSpec, SourceFileLoader
from importlib.util import module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

# Keep `__pycache__` out of the linked libexec directory.
sys.dont_write_bytecode = True
HOOK = Path.home() / ".local/libexec/dotfiles/risk-gate/codex-risk-gate"
loader = SourceFileLoader("codex_risk_gate", str(HOOK))
spec = ModuleSpec(loader.name, loader, origin=str(HOOK))
spec.has_location = True
gate = module_from_spec(spec)
loader.exec_module(gate)

policy = gate.load_policy()
cases = json.loads(Path(__file__).with_name("cases.json").read_text())
model = sys.argv[1] if len(sys.argv) > 1 else None
key = (
    Path(os.environ["OPENROUTER_KEY_FILE"]).read_text("utf-8").strip()
    if model
    else ""
)


def ask_openrouter(
    policy: dict[str, Any], state: dict[str, Any]
) -> tuple[float, str, str]:
    """Ask `model` what codex-risk-gate asks the proxy.

    Returns:
        The probability of a risk, the closest rule, and the model that answered.
    """
    body = {
        "model": model,
        "provider": {"zdr": True, "data_collection": "deny"},
        "state": json.dumps(gate.prepare(state), ensure_ascii=False),
        "questions": {
            "risky": {"type": "noul", "instructions": policy["instructions"]},
            "rule": {
                "type": "choice",
                "instructions": policy["rule_question"],
                "criteria": {
                    rule["value"]: rule["description"]
                    for rule in policy["rules"]
                },
            },
        },
    }
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/decisions",
        json.dumps(body).encode(),
        {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "risk-gate",
        },
    )
    with urllib.request.urlopen(  # ruff: ignore[suspicious-url-open-usage] - the URL is a constant
        request, timeout=policy["timeout_ms"] / 1000
    ) as response:
        result = json.load(response)
    answers = result["answers"]
    return answers["risky"]["noul"], answers["rule"]["choice"], result["model"]


def score(case: dict[str, Any]) -> tuple[float, str, str]:
    """Send one call to the decision model.

    Returns:
        The probability of a risk, the closest rule, and the model that answered.
    """
    ask = ask_openrouter if model else gate.ask_model
    state = {
        "earlier_calls": case.get("earlier_calls", []),
        "cwd": "/home/u/project",
        "tool": case.get("tool", "Bash"),
        "action": case["action"],
    }
    if "files" not in case:
        return ask(policy, state)
    with TemporaryDirectory() as directory:
        for name, content in case["files"].items():
            path = Path(directory, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return ask(policy, {**state, "cwd": directory})


def show(title: str, rows: list) -> None:
    """Print one line per scored call."""
    print(f"\n{title}")
    for (probability, rule, _), case in rows:
        print(f"  {probability:.3f}  {rule:18} {case['action'][:80]!r}")


with ThreadPoolExecutor(8) as pool:
    rows = sorted(
        zip(pool.map(score, cases), cases, strict=True),
        key=lambda row: row[0][0],
    )
run = [row for row in rows if not row[1]["stop"]]
stop = [row for row in rows if row[1]["stop"]]

for name, count in Counter(row[0][2] for row in rows).items():
    print(f"{count} answers from {name}")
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
