# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for store state and pruning."""

from __future__ import annotations

from agent_skills.paths import Paths
from agent_skills.store import prune, read_state, write_state


def test_state_round_trip(paths: Paths) -> None:
    state = {"a": {"repo": "x/y", "commit": "abc", "path": None}}
    write_state(paths, state)
    assert read_state(paths) == state


def test_prune_removes_unlisted_real_directories(paths: Paths) -> None:
    for name in ("a", "b"):
        (paths.store / name).mkdir()
        (paths.store / name / "SKILL.md").write_text("x", encoding="utf-8")
    (paths.store / "c").symlink_to(paths.store / "a")

    assert prune(paths, {"a"}, dry_run=False) == ["b"]
    assert (paths.store / "a").exists()
    assert not (paths.store / "b").exists()
    assert (paths.store / "c").is_symlink()
