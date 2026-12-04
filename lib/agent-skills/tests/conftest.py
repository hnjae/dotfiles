# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Shared fixtures for the agent-skills tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from agent_skills.paths import Paths


@pytest.fixture
def paths(tmp_path: Path) -> Paths:
    """Return live paths rooted in a temporary home."""
    home = tmp_path / "home"
    (home / ".agents").mkdir(parents=True)
    (home / ".local/share/agent-skills/store").mkdir(parents=True)
    return Paths.default(home=home)


@pytest.fixture
def make_skill(paths: Paths):
    """Create a third-party store skill and return its directory."""

    def make(name: str) -> Path:
        skill = paths.store / name
        skill.mkdir()
        (skill / "SKILL.md").write_text(
            f"---\nname: {name}\n---\n",
            encoding="utf-8",
        )
        return skill

    return make


@pytest.fixture
def make_authored(paths: Paths, tmp_path: Path):
    """Create an authored symlink in the store."""

    def make(name: str) -> Path:
        source = tmp_path / "authored" / name
        source.mkdir(parents=True)
        (source / "SKILL.md").write_text(
            f"---\nname: {name}\n---\n",
            encoding="utf-8",
        )
        (paths.store / name).symlink_to(source)
        return source

    return make
