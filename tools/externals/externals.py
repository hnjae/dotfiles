#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Run the command line of externals on this repository."""

from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info < (3, 11):  # ruff: ignore[outdated-version-block]
    print("ERR: python3 3.11+ is required (tomllib)", file=sys.stderr)
    raise SystemExit(1)

sys.dont_write_bytecode = True

PACKAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGE / "src"))

from externals.cli import main  # ruff: ignore[module-import-not-at-top-of-file]

if __name__ == "__main__":
    raise SystemExit(main(PACKAGE.parents[1]))
