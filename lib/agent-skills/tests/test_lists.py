# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for exposure list calculations."""

from __future__ import annotations

import pytest
from agent_skills.paths import AGENT_BY_NAME, AGENTS, Paths
from agent_skills.skills import desired, effective, validate_lists


def lists(**overrides: list[str]) -> dict[str, list[str]]:
    """Return one list per agent with optional overrides."""
    names = {agent.name: [] for agent in AGENTS}
    names.update(overrides)
    return names


def test_desired_adds_global_only_for_claude() -> None:
    global_names = ["a"]
    agent_names = lists(claude=["b"], pi=["c"])
    assert desired(AGENT_BY_NAME["claude"], global_names, agent_names) == [
        "a",
        "b",
    ]
    assert desired(AGENT_BY_NAME["pi"], global_names, agent_names) == ["c"]


def test_effective_includes_scanned_agents() -> None:
    global_names = ["a"]
    agent_names = lists(claude=["b"], opencode=["c"], maki=["d"])
    assert effective(AGENT_BY_NAME["maki"], global_names, agent_names) == {
        "a",
        "b",
        "c",
        "d",
    }
    assert effective(AGENT_BY_NAME["pi"], global_names, agent_names) == {"a"}


def test_validate_lists_rejects_global_overlap(
    paths: Paths,
    make_skill,
) -> None:
    make_skill("a")
    global_names = ["a"]
    agent_names = lists(claude=["a"])
    with pytest.raises(SystemExit):
        validate_lists(paths, global_names, agent_names)


def test_validate_lists_rejects_missing_store(
    paths: Paths,
) -> None:
    global_names = ["a"]
    agent_names = lists()
    with pytest.raises(SystemExit):
        validate_lists(paths, global_names, agent_names)
