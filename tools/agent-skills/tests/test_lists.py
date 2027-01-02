# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for agent target resolution and effective visibility."""

from __future__ import annotations

from agent_skills.models import Manifest, Skill, Source
from agent_skills.paths import (
    AGENT_BY_NAME,
    AGENTS,
    ALL_AGENTS,
    STANDARD_AGENTS,
    STANDARD_SET,
    visible_agents,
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
            Skill("all", ALL_AGENTS, "all"),
            Skill("standard", STANDARD_SET, "standard"),
            Skill("claude", frozenset({"claude"}), "claude"),
            Skill("maki", frozenset({"maki"}), "maki"),
        ),
        agents=ALL_AGENTS,
    )
    return Manifest(defaults=ALL_AGENTS, sources=(source,), authored=())


def test_split_targets() -> None:
    global_skills, claude_skills, per_agent = split_targets(manifest())
    assert [skill.name for skill in global_skills] == ["all", "standard"]
    assert [skill.name for skill in claude_skills] == ["all", "claude"]
    assert [skill.name for skill in per_agent["maki"]] == ["maki"]
    assert per_agent["opencode"] == []


def test_effective_names_accounts_for_compatibility() -> None:
    global_skills, claude_skills, per_agent = split_targets(manifest())
    assert effective_names(
        AGENT_BY_NAME["claude"], global_skills, claude_skills, per_agent
    ) == {"all", "claude"}
    assert effective_names(
        AGENT_BY_NAME["opencode"], global_skills, claude_skills, per_agent
    ) == {"all", "standard", "claude"}
    assert effective_names(
        AGENT_BY_NAME["maki"], global_skills, claude_skills, per_agent
    ) == {"all", "standard", "maki"}
    assert effective_names(
        AGENT_BY_NAME["pi"], global_skills, claude_skills, per_agent
    ) == {"all", "standard"}


def test_intended_names_exclude_leaks() -> None:
    assert intended_names(manifest(), "opencode") == {"all", "standard"}
    assert intended_names(manifest(), "maki") == {"all", "standard", "maki"}


def test_visible_agents_follow_directory_scanning() -> None:
    assert visible_agents(ALL_AGENTS) == ALL_AGENTS
    assert visible_agents(STANDARD_SET) == frozenset(STANDARD_AGENTS)
    assert visible_agents(frozenset({"claude"})) == frozenset(
        {"claude", "opencode"}
    )
    assert visible_agents(frozenset({"opencode"})) == frozenset({"opencode"})
    assert visible_agents(frozenset({"pi"})) == frozenset({"pi"})
    assert visible_agents(frozenset({"dsh"})) == frozenset({"dsh"})
    assert visible_agents(frozenset()) == frozenset()


def test_visible_agents_matches_effective_names() -> None:
    manifest_ = manifest()
    global_skills, claude_skills, per_agent = split_targets(manifest_)
    for skill in manifest_.sources[0].skills:
        seen = {
            agent.name
            for agent in AGENTS
            if skill.name
            in effective_names(agent, global_skills, claude_skills, per_agent)
        }
        assert visible_agents(skill.agents) == seen
