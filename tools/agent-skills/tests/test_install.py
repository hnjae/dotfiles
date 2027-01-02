# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for wildcard install handling."""

from __future__ import annotations

from agent_skills.install import move_installed, pending_installs
from agent_skills.models import Skill, Source
from agent_skills.paths import ALL_AGENTS, Paths


def test_move_installed_wildcard(paths: Paths) -> None:
    for name in ("one", "two"):
        skill = paths.global_dir / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: x\n---\n")

    moved = move_installed(paths, ["*"], "sources/example/skills")

    assert moved == ["one", "two"]
    assert (paths.store / "sources/example/skills/one/SKILL.md").is_file()
    assert (paths.store / "sources/example/skills/two/SKILL.md").is_file()
    assert not (paths.global_dir / "one").exists()


def test_pending_installs_wildcard(paths: Paths) -> None:
    commit = "0123456789abcdef0123456789abcdef01234567"
    source = Source(
        repo="example/skills",
        commit=commit,
        skills=(),
        agents=ALL_AGENTS,
        wildcard=True,
    )
    assert pending_installs(paths, [source], {}, force=False) == [
        (source, None, ["*"])
    ]
    current = {"a": {"repo": "example/skills", "commit": commit, "path": None}}
    assert pending_installs(paths, [source], current, force=False) == []
    expected = Source(
        repo="example/skills",
        commit=commit,
        skills=(Skill("a", ALL_AGENTS, "sources/example/skills/a"),),
        agents=ALL_AGENTS,
        wildcard=True,
    )
    assert pending_installs(paths, [expected], current, force=False) == [
        (expected, None, ["*"])
    ]
    skill = paths.store / "sources/example/skills/a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("x", encoding="utf-8")
    assert pending_installs(paths, [expected], current, force=False) == []
    old = {
        "a": {
            "repo": "example/skills",
            "commit": "0" * 40,
            "path": None,
        }
    }
    assert pending_installs(paths, [source], old, force=False) == [
        (source, None, ["*"])
    ]
