# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Live paths and agent definitions for one run."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

CLI = "skills@1.8"
BUNX = "bunx"
HEADING = "[[source]]"
NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,64}$")


@dataclass(frozen=True)
class Paths:
    """Every live path the commands read or write."""

    home: Path
    store: Path
    state: Path
    legacy_state: Path
    manifest: Path
    lists: Path
    global_list: Path
    global_dir: Path
    authored: Path | None = None

    @classmethod
    def default(
        cls,
        *,
        home: Path | None = None,
        authored: Path | None = None,
    ) -> Paths:
        """Build the default paths for a home directory.

        Returns:
            The live paths below ``home``.
        """
        home = Path.home() if home is None else home
        agents = home / ".agents"
        data = home / ".local/share/agent-skills"
        return cls(
            home=home,
            store=data / "store",
            state=data / "state.json",
            legacy_state=agents / "skills.state.json",
            manifest=agents / "skills.toml",
            lists=agents,
            global_list=agents / "global-skills.txt",
            global_dir=agents / "skills",
            authored=authored,
        )

    def agent_list(self, name: str) -> Path:
        """Return one agent's exposure list.

        Returns:
            The list path below ``lists``.
        """
        return self.lists / f"{name}-skills.txt"


@dataclass(frozen=True)
class Agent:
    """One agent's skill directory and what it inherits by scanning."""

    name: str
    relative: Path
    include_global: bool
    visible_agents: tuple[str, ...] = ()

    def directory(self, paths: Paths) -> Path:
        """Return the agent's live skill directory.

        Returns:
            The directory below ``paths.home``.
        """
        return paths.home / self.relative


AGENTS = (
    Agent("claude", Path(".claude/skills"), include_global=True),
    Agent(
        "opencode",
        Path(".config/opencode/skills"),
        include_global=False,
        visible_agents=("claude",),
    ),
    Agent(
        "maki",
        Path(".config/maki/skills"),
        include_global=False,
        visible_agents=("claude", "opencode"),
    ),
    Agent("vibe", Path(".vibe/skills"), include_global=False),
    Agent("pi", Path(".pi/agent/skills"), include_global=False),
    Agent("codex", Path(".codex/skills/managed"), include_global=False),
)
AGENT_BY_NAME = {agent.name: agent for agent in AGENTS}
