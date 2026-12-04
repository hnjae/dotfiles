# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Read exposure lists, link agent directories, and verify them."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from .files import fail
from .manifest import groups, provenance, read_manifest
from .paths import AGENT_BY_NAME, AGENTS, Paths
from .store import count_skills, installed, read_state, store_entries

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from .paths import Agent


def read_list(path: Path) -> list[str]:
    """Read one exposure list.

    Returns:
        The skill names in the list, without comments or blank lines.
    """
    if not path.is_file():
        fail(f"no exposure list at {path}")
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            names.append(entry)
    return names


def read_global(paths: Paths) -> list[str]:
    """Read the global exposure list.

    Returns:
        The skill names every agent gets.
    """
    return read_list(paths.global_list)


def read_agent(paths: Paths, agent_name: str) -> list[str]:
    """Read one agent's addition list.

    Returns:
        The names added to the global set for the agent.
    """
    return read_list(paths.agent_list(agent_name))


def desired(
    agent: Agent,
    global_names: list[str],
    agent_names: dict[str, list[str]],
) -> list[str]:
    """Return the names the agent's own directory must hold.

    Returns:
        The global names plus the agent's additions, or just the additions.
    """
    names = list(agent_names[agent.name])
    if agent.include_global:
        names = list(global_names) + names
    return names


def effective(
    agent: Agent,
    global_names: list[str],
    agent_names: dict[str, list[str]],
) -> set[str]:
    """Return the managed names the agent can see.

    Returns:
        The global names, the agent's additions, and the additions of the
        agents whose directories it also scans.
    """
    names = set(global_names) | set(agent_names[agent.name])
    for other in agent.visible_agents:
        names |= set(agent_names[other])
    return names


def validate_lists(
    paths: Paths,
    global_names: list[str],
    agent_names: dict[str, list[str]],
) -> None:
    """Reject duplicate names and names missing from the store."""
    seen: set[str] = set()
    for name in global_names:
        if name in seen:
            fail(f"duplicate in global-skills.txt: {name}")
        seen.add(name)
    for agent in AGENTS:
        names = agent_names[agent.name]
        if len(names) != len(set(names)):
            duplicates = sorted(
                name for name in set(names) if names.count(name) > 1
            )
            fail(
                f"duplicate in {agent.name}-skills.txt: "
                + ", ".join(duplicates)
            )
        overlap = sorted(set(names) & set(global_names))
        if overlap:
            fail(
                f"{agent.name}-skills.txt repeats global names: "
                + ", ".join(overlap)
            )
        for name in names:
            if not installed(paths, name):
                fail(
                    f"{name} is listed in {agent.name}-skills.txt "
                    "but not in the store"
                )
    for name in global_names:
        if not installed(paths, name):
            fail(f"{name} is listed in global-skills.txt but not in the store")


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
    """Apply the global and per-agent exposure lists."""
    global_names = read_global(paths)
    agent_names = {
        agent.name: read_agent(paths, agent.name) for agent in AGENTS
    }
    validate_lists(paths, global_names, agent_names)
    sync_dir(paths, paths.global_dir, global_names, dry_run=dry_run)
    for agent in AGENTS:
        sync_dir(
            paths,
            agent.directory(paths),
            desired(agent, global_names, agent_names),
            dry_run=dry_run,
        )
    if dry_run:
        return
    counts = [f"global {len(global_names)}"]
    counts.extend(
        f"{agent.name} {len(effective(agent, global_names, agent_names))}"
        for agent in AGENTS
    )
    print("synced: " + ", ".join(counts))


def show_pool(paths: Paths, _: object) -> int:
    """List store skills that are not in any exposure list.

    Returns:
        The process exit status.
    """
    sources = read_manifest(paths)
    owner = {
        skill.name: source.repo
        for source in sources
        for skill in source.skills
    }
    exposed = set(read_global(paths))
    for agent in AGENTS:
        exposed |= set(read_agent(paths, agent.name))
    hidden: dict[str, list[str]] = {}
    for name, repo in sorted(owner.items()):
        if name not in exposed:
            hidden.setdefault(repo, []).append(name)
    if not hidden:
        print("every listed skill is exposed")
    for repo, names in sorted(hidden.items()):
        print(f"{repo}: {' '.join(names)}")
    unlisted = sorted(
        entry.name
        for entry in store_entries(paths)
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name not in owner
    )
    if unlisted:
        print(f"in the store but not in the manifest: {' '.join(unlisted)}")
    authored = sorted(
        entry.name
        for entry in store_entries(paths)
        if entry.is_symlink() and entry.name not in exposed
    )
    if authored:
        print(f"authored but not exposed: {' '.join(authored)}")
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
    """Check that manifest, store, and exposure lists agree.

    Returns:
        The process exit status.
    """
    sources = read_manifest(paths)
    listed = {skill.name for source in sources for skill in source.skills}
    global_names = read_global(paths)
    agent_names = {
        agent.name: read_agent(paths, agent.name) for agent in AGENTS
    }
    problems: list[str] = []

    problems += [
        f"missing from the store: {name}"
        for name in sorted(
            set(global_names)
            | {name for names in agent_names.values() for name in names}
        )
        if not installed(paths, name)
    ]
    problems += [
        f"in the store but not in the manifest: {entry.name}"
        for entry in store_entries(paths)
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name not in listed
    ]
    managed = {
        entry.name
        for entry in store_entries(paths)
        if (entry / "SKILL.md").is_file()
    }
    problems += [
        f"duplicate in global-skills.txt: {name}"
        for name in sorted(
            {name for name in global_names if global_names.count(name) > 1}
        )
    ]
    for agent in AGENTS:
        names = agent_names[agent.name]
        problems += [
            f"duplicate in {agent.name}-skills.txt: {name}"
            for name in sorted(
                {name for name in names if names.count(name) > 1}
            )
        ]
        problems += [
            f"{agent.name}-skills.txt repeats a global name: {name}"
            for name in sorted(set(names) & set(global_names))
        ]
        problems += check_dir(
            paths,
            agent.directory(paths),
            desired(agent, global_names, agent_names),
        )
    problems += check_dir(paths, paths.global_dir, global_names)
    state = read_state(paths)
    for source in sources:
        for path, names in groups(source).items():
            origin = provenance(source, path)
            problems += [
                f"installed from an older commit, run restore: {name}"
                for name in names
                if name in state and state[name] != origin
            ]

    counts = [f"global {len(global_names)}"]
    counts.extend(
        f"{agent.name} {len(effective(agent, global_names, agent_names))}"
        for agent in AGENTS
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
    if set(agent_names["claude"]) - set(agent_names["opencode"]):
        print("note: claude extras are also visible to opencode and maki")
    if set(agent_names["opencode"]) - set(agent_names["maki"]):
        print("note: opencode extras are also visible to maki")
    for problem in problems:
        print(problem)
    print(
        f"{len(sources)} sources, {len(managed)} managed skills "
        f"({len(listed)} pinned), {len(problems)} problems"
    )
    return 1 if problems else 0


def do_sync(paths: Paths, _: object) -> int:
    """Apply the exposure lists.

    Returns:
        The process exit status.
    """
    sync_exposure(paths)
    return 0


def do_list(paths: Paths, args: argparse.Namespace) -> int:
    """Print the names an agent can see, or the global list.

    Returns:
        The process exit status.
    """
    global_names = read_global(paths)
    if args.agent == "global":
        names = set(global_names)
    else:
        agent = AGENT_BY_NAME[args.agent]
        agent_names = {
            item.name: read_agent(paths, item.name) for item in AGENTS
        }
        names = effective(agent, global_names, agent_names)
    for name in sorted(names):
        print(name)
    return 0
