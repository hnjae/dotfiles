# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Link agent directories from the manifest and verify them."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from .files import fail
from .manifest import groups, provenance, read_manifest
from .paths import AGENT_BY_NAME, AGENTS, STANDARD_AGENTS, STANDARD_SET, Paths
from .store import (
    count_skills,
    installed,
    read_state,
    store_skill_paths,
)

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from .models import Manifest, Skill
    from .paths import Agent


def managed_skills(manifest: Manifest) -> list[Skill]:
    """Return every source and authored skill.

    Returns:
        The skills with their resolved target agents and store paths.
    """
    return [
        skill for source in manifest.sources for skill in source.skills
    ] + [skill for group in manifest.authored for skill in group.skills]


def _by_name(skill: Skill) -> str:
    """Return the sort key of a skill.

    Returns:
        The skill name.
    """
    return skill.name


def split_targets(
    manifest: Manifest,
) -> tuple[list[Skill], list[Skill], dict[str, list[Skill]]]:
    """Split the managed skills by their physical destination.

    Returns:
        The all-standard global skills, the Claude skills, and the subset
        skills for each standard agent.
    """
    global_skills = []
    claude_skills = []
    per_agent = {agent: [] for agent in STANDARD_AGENTS}
    for skill in managed_skills(manifest):
        targets = skill.agents
        if STANDARD_SET.issubset(targets):
            global_skills.append(skill)
        if "claude" in targets:
            claude_skills.append(skill)
        if not STANDARD_SET.issubset(targets):
            for agent in STANDARD_AGENTS:
                if agent in targets:
                    per_agent[agent].append(skill)
    return (
        sorted(global_skills, key=_by_name),
        sorted(claude_skills, key=_by_name),
        {
            agent: sorted(names, key=_by_name)
            for agent, names in per_agent.items()
        },
    )


def _skill_names(skills: list[Skill]) -> set[str]:
    """Return the names of a skill list.

    Returns:
        The skill names.
    """
    return {skill.name for skill in skills}


def effective_names(
    agent: Agent,
    global_skills: list[Skill],
    claude_skills: list[Skill],
    per_agent: dict[str, list[Skill]],
) -> set[str]:
    """Return the managed names an agent can see.

    Returns:
        The names from the global directory (unless the agent is Claude), the
        agent's own directory, and the directories it also scans.
    """
    if agent.name == "claude":
        return _skill_names(claude_skills)
    names = _skill_names(global_skills) if agent.scans_global else set()
    names |= _skill_names(per_agent[agent.name])
    for other in agent.visible_agents:
        if other == "claude":
            names |= _skill_names(claude_skills)
        else:
            names |= _skill_names(per_agent[other])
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


def authored_inventory(paths: Paths) -> set[str]:
    """Return every authored skill directory in the source tree.

    Returns:
        The skill names below ``paths.authored``.
    """
    if paths.authored is None or not paths.authored.is_dir():
        return set()
    return {entry.parent.name for entry in paths.authored.rglob("SKILL.md")}


def sync_dir(
    paths: Paths,
    directory: Path,
    skills: list[Skill],
    *,
    dry_run: bool = False,
) -> None:
    """Make one managed directory hold exactly the listed symlinks.

    Real directories are left alone: Claude's account bucket, Paseo's skills,
    and Codex's system skills are not owned by this list.
    """
    wanted = _skill_names(skills)
    if dry_run:
        print(f"would sync {directory}: {len(wanted)} links")
        return
    if not wanted and not directory.exists() and not directory.is_symlink():
        return
    directory.mkdir(parents=True, exist_ok=True)
    for skill in skills:
        target = paths.store / skill.store_path
        link = directory / skill.name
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
    manifest = read_manifest(paths, names="warn")
    global_skills, claude_skills, per_agent = split_targets(manifest)
    for skill in managed_skills(manifest):
        if not installed(paths, skill.store_path):
            fail(f"{skill.name} is not in the store")
    sync_dir(paths, paths.global_dir, global_skills, dry_run=dry_run)
    for agent in AGENTS:
        agent_skills = (
            claude_skills if agent.name == "claude" else per_agent[agent.name]
        )
        sync_dir(
            paths,
            agent.directory(paths),
            agent_skills,
            dry_run=dry_run,
        )
    if dry_run:
        return
    counts = [
        f"global {len(global_skills)}",
        f"claude {len(claude_skills)}",
    ]
    counts.extend(
        f"{agent.name} "
        f"{len(effective_names(agent, global_skills, claude_skills, per_agent))}"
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
    skills = managed_skills(manifest)
    exposed = {skill.store_path for skill in skills if skill.agents}
    owner = {
        skill.store_path: source.repo
        for source in manifest.sources
        for skill in source.skills
    }
    hidden: dict[str, list[str]] = {}
    for store_path, repo in sorted(owner.items()):
        if store_path not in exposed:
            hidden.setdefault(repo, []).append(store_path.rsplit("/", 1)[-1])
    authored_hidden = sorted(
        {
            skill.name
            for group in manifest.authored
            for skill in group.skills
            if not skill.agents
        }
    )
    authored_listed = {
        skill.name for group in manifest.authored for skill in group.skills
    }
    authored_unlisted = sorted(authored_inventory(paths) - authored_listed)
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
        store_path
        for store_path in store_skill_paths(paths)
        if store_path not in owner
    )
    if unlisted:
        print(f"in the store but not in the manifest: {' '.join(unlisted)}")
    return 0


def check_dir(
    paths: Paths,
    directory: Path,
    skills: list[Skill],
) -> list[str]:
    """Check that one managed directory holds exactly the desired links.

    Returns:
        Human-readable problems.
    """
    problems = []
    wanted = _skill_names(skills)
    for skill in sorted(skills, key=lambda item: item.name):
        link = directory / skill.name
        target = paths.store / skill.store_path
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
    manifest = read_manifest(paths, names="error")
    global_skills, claude_skills, per_agent = split_targets(manifest)
    skills = managed_skills(manifest)
    listed = {
        skill.store_path
        for source in manifest.sources
        for skill in source.skills
    }
    authored_listed = {
        skill.name for group in manifest.authored for skill in group.skills
    }
    problems: list[str] = []

    problems += [
        f"missing from the store: {skill.name}"
        for skill in skills
        if not installed(paths, skill.store_path)
    ]
    problems += [
        f"in the store but not in the manifest: {store_path}"
        for store_path in store_skill_paths(paths)
        if store_path not in listed
    ]
    problems += [
        f"authored skill not in the manifest: {name}"
        for name in sorted(authored_inventory(paths) - authored_listed)
    ]
    problems += check_dir(paths, paths.global_dir, global_skills)
    for agent in AGENTS:
        agent_skills = (
            claude_skills if agent.name == "claude" else per_agent[agent.name]
        )
        problems += check_dir(paths, agent.directory(paths), agent_skills)
    state = read_state(paths)
    for source in manifest.sources:
        for path, skill_group in groups(source).items():
            origin = provenance(source, path)
            problems += [
                f"installed from an older commit, run restore: {skill.name}"
                for skill in skill_group
                if skill.store_path in state
                and state[skill.store_path] != origin
            ]

    counts = [
        f"global {len(global_skills)}",
        f"claude {len(claude_skills)}",
    ]
    counts.extend(
        f"{agent.name} "
        f"{len(effective_names(agent, global_skills, claude_skills, per_agent))}"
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
            agent, global_skills, claude_skills, per_agent
        ) - intended_names(manifest, agent.name)
        if extra:
            print(
                f"note: {agent.name} sees {len(extra)} skills "
                "targeted at other agents"
            )
    for problem in problems:
        print(problem)
    print(
        f"{len(manifest.sources)} sources, {len(skills)} managed skills "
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
    global_skills, claude_skills, per_agent = split_targets(manifest)
    if args.agent == "global":
        names = _skill_names(global_skills)
    else:
        names = effective_names(
            AGENT_BY_NAME[args.agent],
            global_skills,
            claude_skills,
            per_agent,
        )
    for name in sorted(names):
        print(name)
    return 0
