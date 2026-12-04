# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Tests for linking exposure lists into agent directories."""

from __future__ import annotations

from agent_skills.paths import AGENTS, Paths
from agent_skills.skills import sync_exposure, verify

MANIFEST = """\
[[source]]
repo = "example/skills"
hash = "0123456789abcdef0123456789abcdef01234567"
skills = ["a", "b", "c"]
"""


def write_lists(
    write_list,
    *,
    global_names: list[str] | None = None,
    **overrides: list[str],
) -> None:
    """Write one list per agent, plus the global list."""
    write_list("global-skills.txt", global_names or [])
    for agent in AGENTS:
        write_list(
            f"{agent.name}-skills.txt",
            overrides.get(agent.name, []),
        )


def test_sync_exposure_links_each_directory(
    paths: Paths,
    make_skill,
    write_list,
) -> None:
    for name in ("a", "b", "c"):
        make_skill(name)
    paths.manifest.write_text(MANIFEST, encoding="utf-8")
    write_lists(write_list, global_names=["a"], claude=["b"], pi=["c"])

    sync_exposure(paths)

    assert (paths.global_dir / "a").is_symlink()
    assert (paths.home / ".claude/skills/a").is_symlink()
    assert (paths.home / ".claude/skills/b").is_symlink()
    assert not (paths.home / ".claude/skills/c").exists()
    assert (paths.home / ".pi/agent/skills/c").is_symlink()
    assert verify(paths, None) == 0


def test_sync_exposure_leaves_real_directories(
    paths: Paths,
    make_skill,
    write_list,
) -> None:
    make_skill("a")
    paths.manifest.write_text(MANIFEST, encoding="utf-8")
    write_lists(write_list, global_names=["a"])
    real = paths.global_dir / "real"
    real.mkdir(parents=True)

    sync_exposure(paths)

    assert real.is_dir()
    assert not real.is_symlink()


def test_sync_exposure_removes_stale_links(
    paths: Paths,
    make_skill,
    write_list,
) -> None:
    make_skill("a")
    paths.manifest.write_text(MANIFEST, encoding="utf-8")
    write_lists(write_list, global_names=["a"])
    stale = paths.home / ".pi/agent/skills/stale"
    stale.parent.mkdir(parents=True)
    stale.symlink_to(paths.store / "a")

    sync_exposure(paths)

    assert not stale.exists()
    assert not stale.is_symlink()
