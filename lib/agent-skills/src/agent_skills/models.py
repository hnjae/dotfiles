# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Data models shared by the agent-skills commands."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    """One skill directory and the agents that should see it."""

    name: str
    agents: frozenset[str]
    store_path: str
    path: str | None = None


@dataclass(frozen=True)
class Source:
    """One upstream repository pinned at one commit."""

    repo: str
    commit: str
    skills: tuple[Skill, ...]
    agents: frozenset[str]
    path: str | None = None
    ref: str | None = None
    wildcard: bool = False


@dataclass(frozen=True)
class AuthoredGroup:
    """A local group of authored skills under one store subdirectory."""

    path: str | None
    skills: tuple[Skill, ...]
    agents: frozenset[str]


@dataclass(frozen=True)
class Manifest:
    """The parsed manifest with defaults, sources, and authored groups."""

    defaults: frozenset[str]
    sources: tuple[Source, ...]
    authored: tuple[AuthoredGroup, ...]
