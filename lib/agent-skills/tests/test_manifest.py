# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for skills.toml parsing and rewriting."""

from __future__ import annotations

import pytest
from agent_skills.manifest import (
    block_key,
    block_text,
    groups,
    read_manifest,
    split_blocks,
)
from agent_skills.models import Skill, Source
from agent_skills.paths import Paths

MANIFEST = """\
[[source]]
repo = "example/skills"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["a", "b", "c"]
"""


def test_read_manifest(paths: Paths) -> None:
    paths.manifest.write_text(MANIFEST, encoding="utf-8")
    sources = read_manifest(paths)
    assert len(sources) == 1
    assert sources[0].repo == "example/skills"
    assert [skill.name for skill in sources[0].skills] == ["a", "b", "c"]


def test_read_manifest_rejects_duplicates(paths: Paths) -> None:
    paths.manifest.write_text(
        MANIFEST
        + """
[[source]]
repo = "example/other"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["a"]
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
            Skill("root"),
            Skill("nested", "sub/skills"),
        ),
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
        skills=(Skill("a"), Skill("b")),
    )
    block = block_text(source)
    preamble, blocks = split_blocks(block)
    assert preamble == ""
    assert len(blocks) == 1
    assert blocks[0].strip() == block.strip()
    assert block_key(blocks[0]) == ("example/skills", "")
