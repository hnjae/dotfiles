# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for store state and pruning."""

from __future__ import annotations

from agent_skills.paths import Paths
from agent_skills.store import (
    prune,
    read_state,
    store_skill_paths,
    write_state,
)


def test_state_round_trip(paths: Paths) -> None:
    state = {"sources/x/y/a": {"repo": "x/y", "commit": "abc", "path": None}}
    write_state(paths, state)
    assert read_state(paths) == state


def test_prune_keeps_listed_store_paths_and_removes_the_rest(
    paths: Paths,
) -> None:
    kept = paths.store / "sources/example/skills/a"
    removed = paths.store / "sources/example/skills/b"
    stale = paths.store / "sources/example/other/stale"
    legacy = paths.store / "legacy"
    for skill in (kept, removed, stale, legacy):
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("x", encoding="utf-8")
    (paths.store / "link").symlink_to(kept)

    removed_paths = prune(
        paths,
        {"sources/example/skills/a"},
        dry_run=False,
    )

    assert removed_paths == [
        "legacy",
        "sources/example/other/stale",
        "sources/example/skills/b",
    ]
    assert kept.is_dir()
    assert not removed.exists()
    assert not stale.exists()
    assert not legacy.exists()
    assert not (paths.store / "sources/example/other").exists()
    assert (paths.store / "link").is_symlink()


def test_store_skill_paths_lists_namespaced_and_legacy(
    paths: Paths,
) -> None:
    for skill in (
        paths.store / "sources/example/skills/a",
        paths.store / "legacy",
    ):
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("x", encoding="utf-8")
    (paths.store / "link").symlink_to(paths.store / "sources/example/skills/a")

    assert store_skill_paths(paths) == [
        "legacy",
        "sources/example/skills/a",
    ]
