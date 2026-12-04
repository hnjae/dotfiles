# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Data models shared by the agent-skills commands."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    """One skill directory to install from a repository."""

    name: str
    path: str | None = None


@dataclass(frozen=True)
class Source:
    """One upstream repository pinned at one commit."""

    repo: str
    commit: str
    skills: tuple[Skill, ...]
    path: str | None = None
    ref: str | None = None
