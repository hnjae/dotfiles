# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Small file helpers shared by the agent-skills commands."""

from __future__ import annotations

import shutil
import sys
from typing import TYPE_CHECKING, NoReturn

if TYPE_CHECKING:
    from pathlib import Path


def fail(message: str) -> NoReturn:
    """Print a runtime error and stop.

    Raises:
        SystemExit: Always, with status 1.
    """
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def warn(message: str) -> None:
    """Print a problem that does not stop the command."""
    print(f"warning: {message}", file=sys.stderr)


def fail_config(message: str) -> NoReturn:
    """Print a manifest or usage error and stop.

    Raises:
        SystemExit: Always, with status 2.
    """
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(2)


def write_text(path: Path, body: str) -> None:
    """Write a file atomically, skipping the write when nothing changes.

    The live manifest and lists are symlinks into the dotfiles repository.
    Resolve them before replacing so an edit reaches the tracked file instead
    of turning the symlink into a regular file.
    """
    target = path.resolve() if path.is_symlink() else path
    if target.is_file() and target.read_text(encoding="utf-8") == body:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(body, encoding="utf-8")
    temporary.replace(target)


def remove_path(path: Path) -> None:
    """Remove a directory or a symlink."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)
