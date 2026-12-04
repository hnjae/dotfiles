# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Store, state, and pruning helpers."""

from __future__ import annotations

import json
import shutil
from typing import TYPE_CHECKING

from .files import write_text

if TYPE_CHECKING:
    from pathlib import Path

    from .paths import Paths


def installed(paths: Paths, store_path: str) -> bool:
    """Return whether the store holds a working copy of the skill.

    Returns:
        Whether ``store_path`` holds a SKILL.md.
    """
    return (paths.store / store_path / "SKILL.md").is_file()


def store_entries(paths: Paths) -> list[Path]:
    """List the store, tolerating a machine that has not restored yet.

    Returns:
        The store entries, or an empty list before the first restore.
    """
    return sorted(paths.store.iterdir()) if paths.store.is_dir() else []


def read_state(paths: Paths) -> dict[str, dict[str, str | None]]:
    """Read which commit and subpath each installed skill came from.

    Returns:
        The recorded provenance, empty without a state file.
    """
    path = paths.state if paths.state.is_file() else paths.legacy_state
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_state(
    paths: Paths,
    state: dict[str, dict[str, str | None]],
) -> None:
    """Record provenance for the store, sorted to keep diffs stable."""
    body = json.dumps(dict(sorted(state.items())), indent=2)
    write_text(paths.state, f"{body}\n")


def prune(
    paths: Paths,
    desired_names: set[str],
    *,
    dry_run: bool,
) -> list[str]:
    """Remove store directories the manifest does not list.

    Symlinks are authored skills and belong to dotbot, never to this script.

    Returns:
        The removed names, or those a dry run would remove.
    """
    removed = []
    if not paths.store.is_dir():
        return removed
    for entry in sorted(paths.store.iterdir()):
        if (
            entry.name in desired_names
            or entry.is_symlink()
            or not entry.is_dir()
        ):
            continue
        removed.append(entry.name)
        if not dry_run:
            shutil.rmtree(entry)
    return removed


def count_skills(root: Path, pattern: str = "*/SKILL.md") -> int:
    """Count skill directories below a root.

    Returns:
        The number of matching SKILL.md parents.
    """
    if not root.is_dir():
        return 0
    return len({path.parent.name for path in root.glob(pattern)})
