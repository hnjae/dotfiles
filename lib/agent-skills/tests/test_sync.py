# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for linking manifest targets into agent directories."""

from __future__ import annotations

from agent_skills.paths import Paths
from agent_skills.skills import sync_exposure, verify
from agent_skills.store import write_state

MANIFEST = """\
[defaults]
agents = "*"

[[authored]]
skills = ["a"]

[[source]]
repo = "example/all"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["b"]

[[source]]
repo = "example/standard"
hash = "0123456789abcdef0123456789abcdef01234567"
agents = { exclude = ["claude"] }
skills = ["c"]

[[source]]
repo = "example/maki"
hash = "0123456789abcdef0123456789abcdef01234567"
agents = ["maki"]
skills = ["d"]

[[source]]
repo = "example/claude"
hash = "0123456789abcdef0123456789abcdef01234567"
agents = ["claude"]
skills = ["e"]
"""


def test_sync_exposure_uses_global_claude_and_subset(
    paths: Paths,
    make_skill,
    make_authored,
) -> None:
    make_authored("a")
    for name in ("b", "c", "d", "e"):
        make_skill(name)
    paths.manifest.write_text(MANIFEST, encoding="utf-8")

    sync_exposure(paths)

    global_dir = paths.global_dir
    claude_dir = paths.home / ".claude/skills"
    maki_dir = paths.home / ".config/maki/skills"
    assert {entry.name for entry in global_dir.iterdir()} == {"a", "b", "c"}
    assert {entry.name for entry in claude_dir.iterdir()} == {"a", "b", "e"}
    assert {entry.name for entry in maki_dir.iterdir()} == {"d"}
    assert not (paths.home / ".config/opencode/skills").exists()
    assert verify(paths, None) == 0


def test_sync_exposure_leaves_real_directories(
    paths: Paths,
    make_skill,
) -> None:
    make_skill("a")
    paths.manifest.write_text(
        """\
[[source]]
repo = "example/skills"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["a"]
""",
        encoding="utf-8",
    )
    real = paths.global_dir / "real"
    real.mkdir(parents=True)

    sync_exposure(paths)

    assert real.is_dir()
    assert not real.is_symlink()


def test_sync_exposure_links_grouped_authored_skill(
    paths: Paths,
    make_authored_group,
) -> None:
    make_authored_group("intent", "g")
    paths.manifest.write_text(
        """\
[[authored]]
path = "intent"
skills = ["g"]
""",
        encoding="utf-8",
    )

    sync_exposure(paths)

    link = paths.home / ".agents/skills/g"
    assert link.is_symlink()
    assert link.readlink() == paths.store / "intent/g"
    assert verify(paths, None) == 0


def test_sync_exposure_hides_excluded_skill(
    paths: Paths,
    make_skill,
) -> None:
    commit = "0123456789abcdef0123456789abcdef01234567"
    for name in ("a", "b"):
        make_skill(name)
    write_state(
        paths,
        {
            name: {"repo": "example/skills", "commit": commit, "path": None}
            for name in ("a", "b")
        },
    )
    paths.manifest.write_text(
        f"""\
[[source]]
repo = "example/skills"
hash = "{commit}"
skills = {{ exclude = ["b"] }}
""",
        encoding="utf-8",
    )

    sync_exposure(paths)

    assert {entry.name for entry in paths.global_dir.iterdir()} == {"a"}
    assert not (paths.home / ".claude/skills/b").exists()
    assert (paths.store / "b").is_dir()
    assert verify(paths, None) == 0


def test_removing_an_exclusion_links_without_refetch(
    paths: Paths,
    make_skill,
) -> None:
    commit = "0123456789abcdef0123456789abcdef01234567"
    for name in ("a", "b"):
        make_skill(name)
    write_state(
        paths,
        {
            name: {"repo": "example/skills", "commit": commit, "path": None}
            for name in ("a", "b")
        },
    )
    block = """\
[[source]]
repo = "example/skills"
hash = "{commit}"
skills = {skills}
"""
    paths.manifest.write_text(
        block.format(commit=commit, skills='{ exclude = ["b"] }'),
        encoding="utf-8",
    )
    sync_exposure(paths)
    paths.manifest.write_text(
        block.format(commit=commit, skills='"*"'),
        encoding="utf-8",
    )

    sync_exposure(paths)

    assert {entry.name for entry in paths.global_dir.iterdir()} == {"a", "b"}
    assert verify(paths, None) == 0


def test_sync_exposure_removes_stale_links(
    paths: Paths,
    make_skill,
) -> None:
    make_skill("a")
    paths.manifest.write_text(
        """\
[[source]]
repo = "example/skills"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["a"]
""",
        encoding="utf-8",
    )
    stale = paths.home / ".pi/agent/skills/stale"
    stale.parent.mkdir(parents=True)
    stale.symlink_to(paths.store / "a")

    sync_exposure(paths)

    assert not stale.exists()
    assert not stale.is_symlink()
