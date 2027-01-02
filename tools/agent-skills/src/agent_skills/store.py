# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Store, state, and pruning helpers."""

from __future__ import annotations

import json
import shutil
from typing import TYPE_CHECKING

from .files import write_text
from .paths import SOURCES

if TYPE_CHECKING:
    from pathlib import Path

    from .paths import Paths


def installed(paths: Paths, store_path: str) -> bool:
    """Return whether the store holds a working copy of the skill.

    Returns:
        Whether ``store_path`` holds a SKILL.md.
    """
    return (paths.store / store_path / "SKILL.md").is_file()


def read_state(paths: Paths) -> dict[str, dict[str, str | None]]:
    """Read which commit and subpath each store path came from.

    Returns:
        The recorded provenance keyed by store path, empty without a state
        file.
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


def _skill_dirs(root: Path) -> list[Path]:
    """Return the skill directories below a store namespace.

    Returns:
        Every directory holding a SKILL.md, without descending into one.
    """
    found = []
    for entry in sorted(root.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if (entry / "SKILL.md").is_file():
            found.append(entry)
        else:
            found.extend(_skill_dirs(entry))
    return found


def _remove_empty_dirs(root: Path) -> None:
    """Remove empty directories below a store namespace."""
    for entry in sorted(root.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        _remove_empty_dirs(entry)
        if not any(entry.iterdir()):
            entry.rmdir()


def prune(
    paths: Paths,
    desired: set[str],
    *,
    dry_run: bool,
) -> list[str]:
    """Remove store skills the manifest does not list.

    Third-party skills live below the ``sources`` namespace; a real directory
    at the top level is a leftover from the flat layout. Symlinks are authored
    skills and belong to the linker, never to this package.

    Returns:
        The removed store paths, or those a dry run would remove.
    """
    removed = []
    if not paths.store.is_dir():
        return removed
    for entry in sorted(paths.store.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if entry.name != SOURCES:
            removed.append(entry.name)
            if not dry_run:
                shutil.rmtree(entry)
            continue
        for skill_dir in _skill_dirs(entry):
            store_path = skill_dir.relative_to(paths.store).as_posix()
            if store_path in desired:
                continue
            removed.append(store_path)
            if not dry_run:
                shutil.rmtree(skill_dir)
        if not dry_run:
            _remove_empty_dirs(entry)
    return removed


def store_skill_paths(paths: Paths) -> list[str]:
    """List the store paths of installed third-party skills.

    Returns:
        The namespaced store paths, plus any real top-level directory left
        by the flat layout.
    """
    if not paths.store.is_dir():
        return []
    found = []
    for entry in sorted(paths.store.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if entry.name == SOURCES:
            found.extend(
                skill.relative_to(paths.store).as_posix()
                for skill in _skill_dirs(entry)
            )
        elif (entry / "SKILL.md").is_file():
            found.append(entry.name)
    return sorted(found)


def count_skills(root: Path, pattern: str = "*/SKILL.md") -> int:
    """Count skill directories below a root.

    Returns:
        The number of matching SKILL.md parents.
    """
    if not root.is_dir():
        return 0
    return len({path.parent.name for path in root.glob(pattern)})
