#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

"""Run the agent-skills package from the dotfiles repository."""

from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info < (3, 11):  # ruff: ignore[outdated-version-block]
    print(
        "ERR: python3 3.11+ is required (tomllib)",
        file=sys.stderr,
    )
    raise SystemExit(1)

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/agent-skills/src"))

from agent_skills.cli import main  # ruff: ignore[module-import-not-at-top-of-file]

if __name__ == "__main__":
    raise SystemExit(
        main(
            authored_dir=REPO
            / "modules/agent-skills/link/data/agent-skills/store"
        )
    )
