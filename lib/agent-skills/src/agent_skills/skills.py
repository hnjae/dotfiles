# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Link agent directories from the manifest and verify them."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from .files import fail
from .manifest import groups, provenance, read_manifest
from .paths import AGENT_BY_NAME, AGENTS, STANDARD_AGENTS, STANDARD_SET, Paths
from .store import count_skills, installed, read_state, store_entries

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from .models import Manifest, Skill
    from .paths import Agent


def managed_skills(manifest: Manifest) -> list[Skill]:
    """Return every source and authored skill.

    Returns:
        The skills with their resolved target agents.
    """
    return [
        skill for source in manifest.sources for skill in source.skills
    ] + list(manifest.authored)


def split_targets(
    manifest: Manifest,
) -> tuple[list[str], list[str], dict[str, list[str]]]:
    """Split the managed skills by their physical destination.

    Returns:
        The all-standard global names, the Claude names, and the subset names
        for each standard agent.
    """
    global_names = []
    claude_names = []
    per_agent = {agent: [] for agent in STANDARD_AGENTS}
    for skill in managed_skills(manifest):
        targets = skill.agents
        if STANDARD_SET.issubset(targets):
            global_names.append(skill.name)
        if "claude" in targets:
            claude_names.append(skill.name)
        if not STANDARD_SET.issubset(targets):
            for agent in STANDARD_AGENTS:
                if agent in targets:
                    per_agent[agent].append(skill.name)
    return (
        sorted(global_names),
        sorted(claude_names),
        {agent: sorted(names) for agent, names in per_agent.items()},
    )


def effective_names(
    agent: Agent,
    global_names: list[str],
    claude_names: list[str],
    per_agent: dict[str, list[str]],
) -> set[str]:
    """Return the managed names an agent can see.

    Returns:
        The names from the global directory (unless the agent is Claude), the
        agent's own directory, and the directories it also scans.
    """
    if agent.name == "claude":
        return set(claude_names)
    names = set(global_names) if agent.scans_global else set()
    names |= set(per_agent[agent.name])
    for other in agent.visible_agents:
        if other == "claude":
            names |= set(claude_names)
        else:
            names |= set(per_agent[other])
    return names


def intended_names(manifest: Manifest, agent_name: str) -> set[str]:
    """Return the names explicitly targeted at one agent.

    Returns:
        The skills whose target set contains the agent.
    """
    return {
        skill.name
        for skill in managed_skills(manifest)
        if agent_name in skill.agents
    }


def sync_dir(
    paths: Paths,
    directory: Path,
    names: list[str],
    *,
    dry_run: bool = False,
) -> None:
    """Make one managed directory hold exactly the listed symlinks.

    Real directories are left alone: Claude's account bucket, Paseo's skills,
    and Codex's system skills are not owned by this list.
    """
    wanted = set(names)
    if dry_run:
        print(f"would sync {directory}: {len(wanted)} links")
        return
    if not wanted and not directory.exists() and not directory.is_symlink():
        return
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        target = paths.store / name
        link = directory / name
        if link.is_symlink():
            if str(link.readlink()) == str(target):
                continue
            link.unlink()
        elif link.exists():
            print(
                f"skip {link}: a real directory is in the way",
                file=sys.stderr,
            )
            continue
        link.symlink_to(target)
    for entry in sorted(directory.iterdir()):
        if not entry.is_symlink() or entry.name in wanted:
            continue
        entry.unlink()


def sync_exposure(paths: Paths, *, dry_run: bool = False) -> None:
    """Apply the manifest's per-skill agent targets."""
    manifest = read_manifest(paths)
    global_names, claude_names, per_agent = split_targets(manifest)
    for skill in managed_skills(manifest):
        if not installed(paths, skill.name):
            fail(f"{skill.name} is not in the store")
    sync_dir(paths, paths.global_dir, global_names, dry_run=dry_run)
    for agent in AGENTS:
        names = (
            claude_names if agent.name == "claude" else per_agent[agent.name]
        )
        sync_dir(
            paths,
            agent.directory(paths),
            names,
            dry_run=dry_run,
        )
    if dry_run:
        return
    counts = [
        f"global {len(global_names)}",
        f"claude {len(claude_names)}",
    ]
    counts.extend(
        f"{agent.name} "
        f"{len(effective_names(agent, global_names, claude_names, per_agent))}"
        for agent in AGENTS
        if agent.name != "claude"
    )
    print("synced: " + ", ".join(counts))


def show_pool(paths: Paths, _: object) -> int:
    """List store skills that are not targeted at any agent.

    Returns:
        The process exit status.
    """
    manifest = read_manifest(paths)
    exposed = {
        skill.name for skill in managed_skills(manifest) if skill.agents
    }
    owner = {
        skill.name: source.repo
        for source in manifest.sources
        for skill in source.skills
    }
    hidden: dict[str, list[str]] = {}
    for name, repo in sorted(owner.items()):
        if name not in exposed:
            hidden.setdefault(repo, []).append(name)
    authored_hidden = [
        skill.name for skill in manifest.authored if not skill.agents
    ]
    authored_listed = {skill.name for skill in manifest.authored}
    authored_unlisted = sorted(
        entry.name
        for entry in store_entries(paths)
        if entry.is_symlink() and entry.name not in authored_listed
    )
    if not hidden and not authored_hidden and not authored_unlisted:
        print("every listed skill is exposed")
    for repo, names in sorted(hidden.items()):
        print(f"{repo}: {' '.join(names)}")
    if authored_hidden:
        print(f"authored but not exposed: {' '.join(authored_hidden)}")
    if authored_unlisted:
        print(
            f"authored but not in the manifest: {' '.join(authored_unlisted)}"
        )
    unlisted = sorted(
        entry.name
        for entry in store_entries(paths)
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name not in owner
    )
    if unlisted:
        print(f"in the store but not in the manifest: {' '.join(unlisted)}")
    return 0


def check_dir(
    paths: Paths,
    directory: Path,
    names: list[str],
) -> list[str]:
    """Check that one managed directory holds exactly the desired links.

    Returns:
        Human-readable problems.
    """
    problems = []
    wanted = set(names)
    for name in sorted(wanted):
        link = directory / name
        target = paths.store / name
        if link.is_symlink():
            current = link.readlink()
            if current != target:
                problems.append(f"wrong link: {link} -> {current}")
        elif link.exists():
            problems.append(f"real directory in the way: {link}")
        else:
            problems.append(f"missing link: {link}")
    if directory.is_dir():
        problems.extend(
            f"stale link: {entry}"
            for entry in sorted(directory.iterdir())
            if entry.is_symlink() and entry.name not in wanted
        )
    return problems


def verify(paths: Paths, _: object) -> int:
    """Check that manifest, store, and agent directories agree.

    Returns:
        The process exit status.
    """
    manifest = read_manifest(paths)
    global_names, claude_names, per_agent = split_targets(manifest)
    listed = {
        skill.name for source in manifest.sources for skill in source.skills
    }
    problems: list[str] = []

    problems += [
        f"missing from the store: {skill.name}"
        for skill in managed_skills(manifest)
        if not installed(paths, skill.name)
    ]
    problems += [
        f"in the store but not in the manifest: {entry.name}"
        for entry in store_entries(paths)
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name not in listed
    ]
    authored_listed = {skill.name for skill in manifest.authored}
    problems += [
        f"authored skill not in the manifest: {entry.name}"
        for entry in store_entries(paths)
        if entry.is_symlink() and entry.name not in authored_listed
    ]
    managed = {
        entry.name
        for entry in store_entries(paths)
        if (entry / "SKILL.md").is_file()
    }
    problems += check_dir(paths, paths.global_dir, global_names)
    for agent in AGENTS:
        names = (
            claude_names if agent.name == "claude" else per_agent[agent.name]
        )
        problems += check_dir(paths, agent.directory(paths), names)
    state = read_state(paths)
    for source in manifest.sources:
        for path, names in groups(source).items():
            origin = provenance(source, path)
            problems += [
                f"installed from an older commit, run restore: {name}"
                for name in names
                if name in state and state[name] != origin
            ]

    counts = [
        f"global {len(global_names)}",
        f"claude {len(claude_names)}",
    ]
    counts.extend(
        f"{agent.name} "
        f"{len(effective_names(agent, global_names, claude_names, per_agent))}"
        for agent in AGENTS
        if agent.name != "claude"
    )
    print("effective managed: " + ", ".join(counts))
    unmanaged = [
        (
            "~/.claude/skills/synced",
            paths.home / ".claude/skills/synced",
            "**/SKILL.md",
        ),
        (
            "~/.claude/skills/paseo*",
            paths.home / ".claude/skills",
            "paseo*/SKILL.md",
        ),
        ("~/.agents/skills/paseo*", paths.global_dir, "paseo*/SKILL.md"),
        (
            "~/.codex/skills/.system",
            paths.home / ".codex/skills/.system",
            "*/SKILL.md",
        ),
    ]
    for label, root, pattern in unmanaged:
        count = count_skills(root, pattern)
        if count:
            print(f"unmanaged: {label}: {count}")
    for agent in AGENTS:
        extra = effective_names(
            agent, global_names, claude_names, per_agent
        ) - intended_names(manifest, agent.name)
        if extra:
            print(
                f"note: {agent.name} sees {len(extra)} skills "
                "targeted at other agents"
            )
    for problem in problems:
        print(problem)
    print(
        f"{len(manifest.sources)} sources, {len(managed)} managed skills "
        f"({len(listed)} pinned), {len(problems)} problems"
    )
    return 1 if problems else 0


def do_sync(paths: Paths, _: object) -> int:
    """Apply the manifest's targets.

    Returns:
        The process exit status.
    """
    sync_exposure(paths)
    return 0


def do_list(paths: Paths, args: argparse.Namespace) -> int:
    """Print the names an agent can see, or the global directory set.

    Returns:
        The process exit status.
    """
    manifest = read_manifest(paths)
    global_names, claude_names, per_agent = split_targets(manifest)
    if args.agent == "global":
        names = set(global_names)
    else:
        names = effective_names(
            AGENT_BY_NAME[args.agent],
            global_names,
            claude_names,
            per_agent,
        )
    for name in sorted(names):
        print(name)
    return 0
