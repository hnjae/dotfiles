# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for skills.toml parsing and rewriting."""

from __future__ import annotations

from dataclasses import replace

import pytest
from agent_skills.manifest import (
    block_key,
    block_text,
    groups,
    parse_agents,
    read_manifest,
    split_blocks,
    write_manifest,
)
from agent_skills.models import Skill, Source
from agent_skills.paths import ALL_AGENTS, Paths
from agent_skills.store import write_state

MANIFEST = """\
[defaults]
agents = "*"

[[authored]]
skills = ["a"]

[[authored]]
path = "group"
skills = ["g"]

[[source]]
repo = "example/skills"
hash = "0123456789abcdef0123456789abcdef01234567"
agents = { exclude = ["claude"] }
skills = [
  "b",
  { name = "c", agents = ["claude"] },
]
"""


def test_read_manifest_resolves_defaults_and_overrides(paths: Paths) -> None:
    paths.manifest.write_text(MANIFEST, encoding="utf-8")
    manifest = read_manifest(paths)
    assert manifest.defaults == ALL_AGENTS
    root, group = manifest.authored
    assert root.path is None
    assert root.skills[0].name == "a"
    assert root.skills[0].agents == ALL_AGENTS
    assert root.skills[0].store_path == "a"
    assert group.path == "group"
    assert group.skills[0].name == "g"
    assert group.skills[0].store_path == "group/g"
    source = manifest.sources[0]
    assert source.agents == ALL_AGENTS - {"claude"}
    assert [skill.name for skill in source.skills] == ["b", "c"]
    assert source.skills[0].agents == ALL_AGENTS - {"claude"}
    assert source.skills[1].agents == frozenset({"claude"})
    assert source.skills[0].store_path == "b"


def test_parse_agents_include_and_exclude() -> None:
    assert parse_agents("*", ALL_AGENTS) == ALL_AGENTS
    assert parse_agents(
        {"include": ["claude", "opencode"], "exclude": ["maki"]},
        ALL_AGENTS,
    ) == frozenset({"claude", "opencode"})
    assert parse_agents([], ALL_AGENTS) == frozenset()


def test_parse_agents_rejects_unknown_name() -> None:
    with pytest.raises(SystemExit):
        parse_agents(["unknown"], ALL_AGENTS)


def test_read_manifest_rejects_duplicates(paths: Paths) -> None:
    paths.manifest.write_text(
        MANIFEST
        + """
[[source]]
repo = "example/other"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["b"]
""",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit):
        read_manifest(paths)


def test_groups_use_skill_path() -> None:
    source = Source(
        repo="example/skills",
        commit="0123456789abcdef0123456789abcdef01234567",
        skills=(
            Skill("root", ALL_AGENTS, "root"),
            Skill("nested", ALL_AGENTS, "nested", "sub/skills"),
        ),
        agents=ALL_AGENTS,
        path="skills",
    )
    assert groups(source) == {
        "skills": ["root"],
        "sub/skills": ["nested"],
    }


def test_block_round_trip() -> None:
    source = Source(
        repo="example/skills",
        commit="0123456789abcdef0123456789abcdef01234567",
        skills=(
            Skill("a", ALL_AGENTS, "a"),
            Skill("b", ALL_AGENTS, "b"),
        ),
        agents=ALL_AGENTS,
    )
    block = block_text(source)
    preamble, blocks = split_blocks(block)
    assert preamble == ""
    assert len(blocks) == 1
    assert blocks[0].strip() == block.strip()
    assert block_key(blocks[0]) == ("example/skills", "")


def test_authored_wildcard_discovers_group_skills(
    paths: Paths,
    tmp_path,
) -> None:
    authored = tmp_path / "authored" / "group"
    for name in ("one", "two"):
        (authored / name).mkdir(parents=True)
        (authored / name / "SKILL.md").write_text(
            f"---\nname: {name}\n---\n",
            encoding="utf-8",
        )
    test_paths = replace(paths, authored=tmp_path / "authored")
    test_paths.manifest.write_text(
        """\
[[authored]]
path = "group"
skills = "*"
""",
        encoding="utf-8",
    )
    manifest = read_manifest(test_paths)
    group = manifest.authored[0]
    assert [skill.name for skill in group.skills] == ["one", "two"]
    assert [skill.store_path for skill in group.skills] == [
        "group/one",
        "group/two",
    ]


def test_source_wildcard_expands_from_state(paths: Paths) -> None:
    commit = "0123456789abcdef0123456789abcdef01234567"
    paths.manifest.write_text(
        f"""\
[[source]]
repo = "example/skills"
hash = "{commit}"
skills = "*"
""",
        encoding="utf-8",
    )
    write_state(
        paths,
        {
            "a": {"repo": "example/skills", "commit": commit, "path": None},
            "b": {"repo": "example/skills", "commit": commit, "path": None},
            "other": {"repo": "other/skills", "commit": commit, "path": None},
        },
    )
    manifest = read_manifest(paths)
    source = manifest.sources[0]
    assert source.wildcard
    assert [skill.name for skill in source.skills] == ["a", "b"]
    assert [skill.store_path for skill in source.skills] == ["a", "b"]


def test_manifest_preamble_is_preserved(paths: Paths) -> None:
    body = """\
[defaults]
agents = "*"

[[authored]]
skills = ["a"]

[[source]]
repo = "example/skills"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["b"]
"""
    paths.manifest.write_text(body, encoding="utf-8")
    preamble, blocks = split_blocks(body)
    write_manifest(paths, preamble, blocks)
    written = paths.manifest.read_text(encoding="utf-8")
    assert "[defaults]" in written
    assert "[[authored]]" in written
    manifest = read_manifest(paths)
    assert [skill.name for skill in manifest.authored[0].skills] == ["a"]
