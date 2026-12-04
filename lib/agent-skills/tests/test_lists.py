# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for agent target resolution and effective visibility."""

from __future__ import annotations

from agent_skills.models import Manifest, Skill, Source
from agent_skills.paths import (
    AGENT_BY_NAME,
    ALL_AGENTS,
    STANDARD_SET,
)
from agent_skills.skills import (
    effective_names,
    intended_names,
    split_targets,
)


def manifest() -> Manifest:
    """Return one manifest with every target shape."""
    source = Source(
        repo="example/skills",
        commit="0123456789abcdef0123456789abcdef01234567",
        skills=(
            Skill("all", ALL_AGENTS),
            Skill("standard", STANDARD_SET),
            Skill("claude", frozenset({"claude"})),
            Skill("maki", frozenset({"maki"})),
        ),
        agents=ALL_AGENTS,
    )
    return Manifest(defaults=ALL_AGENTS, sources=(source,), authored=())


def test_split_targets() -> None:
    global_names, claude_names, per_agent = split_targets(manifest())
    assert global_names == ["all", "standard"]
    assert claude_names == ["all", "claude"]
    assert per_agent["maki"] == ["maki"]
    assert per_agent["opencode"] == []


def test_effective_names_accounts_for_compatibility() -> None:
    global_names, claude_names, per_agent = split_targets(manifest())
    assert effective_names(
        AGENT_BY_NAME["claude"], global_names, claude_names, per_agent
    ) == {"all", "claude"}
    assert effective_names(
        AGENT_BY_NAME["opencode"], global_names, claude_names, per_agent
    ) == {"all", "standard", "claude"}
    assert effective_names(
        AGENT_BY_NAME["maki"], global_names, claude_names, per_agent
    ) == {"all", "standard", "claude", "maki"}
    assert effective_names(
        AGENT_BY_NAME["vibe"], global_names, claude_names, per_agent
    ) == {"all", "standard"}


def test_intended_names_exclude_leaks() -> None:
    assert intended_names(manifest(), "opencode") == {"all", "standard"}
    assert intended_names(manifest(), "maki") == {"all", "standard", "maki"}
