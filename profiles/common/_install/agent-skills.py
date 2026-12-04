#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

"""Install the agent skills pinned in skills.toml and expose them per agent.

`~/.local/share/agent-skills/store/` is the installed store. No agent scans
it. `~/.agents/skills/` is the standard global directory: it holds the skills
in `~/.agents/global-skills.txt` and is read by pi, OpenCode, Maki, Vibe, and
Codex. Claude Code reads only `~/.claude/skills`, so that directory holds the
global skills plus the additions in `~/.agents/claude-skills.txt`. Every other
agent's `<agent>-skills.txt` adds to the global set in its own directory.

Each fetch is a `git clone` of one upstream repository at the commit recorded
in the manifest, done by the `skills` CLI. Only the selected skill directories
are copied into the store.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

CLI = "skills@1.8"
BUNX = "bunx"
HOME = Path.home()
STORE = HOME / ".local/share/agent-skills/store"
STATE = HOME / ".local/share/agent-skills/state.json"
LEGACY_STATE = HOME / ".agents/skills.state.json"
MANIFEST = HOME / ".agents/skills.toml"
LISTS = HOME / ".agents"
GLOBAL_LIST = LISTS / "global-skills.txt"
GLOBAL_DIR = LISTS / "skills"
AUTHORED = (
    Path(__file__).resolve().parents[1] / "xdg-data-home+agent-skills+store"
)
NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,64}$")
HEADING = "[[source]]"


@dataclass(frozen=True)
class Agent:
    """One agent's skill directory and what it inherits by scanning."""

    name: str
    directory: Path
    include_global: bool
    visible_agents: tuple[str, ...] = ()


AGENTS = (
    Agent("claude", HOME / ".claude/skills", include_global=True),
    Agent(
        "opencode",
        HOME / ".config/opencode/skills",
        include_global=False,
        visible_agents=("claude",),
    ),
    Agent(
        "maki",
        HOME / ".config/maki/skills",
        include_global=False,
        visible_agents=("claude", "opencode"),
    ),
    Agent("vibe", HOME / ".vibe/skills", include_global=False),
    Agent("pi", HOME / ".pi/agent/skills", include_global=False),
    Agent("codex", HOME / ".codex/skills/managed", include_global=False),
)
AGENT_BY_NAME = {agent.name: agent for agent in AGENTS}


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


def fail(message: str) -> None:
    """Print an error and stop.

    Raises:
        SystemExit: Always, with status 1.
    """
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def check_path(repo: str, path: str) -> None:
    """Reject a subpath that could escape the repository."""
    if path.startswith("/") or ".." in Path(path).parts:
        fail(f"bad path for {repo}: {path!r}")


def read_manifest() -> list[Source]:
    """Parse and validate skills.toml.

    Returns:
        The validated sources.
    """
    if not MANIFEST.is_file():
        fail(f"no manifest at {MANIFEST}")
    raw = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))
    sources = []
    for block in raw.get("source", []):
        repo = str(block.get("repo", ""))
        if not REPO_RE.match(repo):
            fail(f"bad repo {repo!r}; expected owner/name")
        commit = str(block.get("hash", ""))
        if not COMMIT_RE.match(commit):
            fail(f"bad hash for {repo}: {commit!r}")
        path = block.get("path")
        if path is not None:
            check_path(repo, str(path))
            path = str(path)
        skills = []
        for entry in block.get("skills", []):
            if isinstance(entry, str):
                skills.append(Skill(entry))
                continue
            inner = entry.get("path")
            if inner is not None:
                check_path(repo, str(inner))
            skills.append(Skill(str(entry["name"]), inner))
        ref = block.get("ref")
        sources.append(
            Source(
                repo=repo,
                commit=commit,
                skills=tuple(skills),
                path=path,
                ref=None if ref is None else str(ref),
            )
        )
    validate(sources)
    return sources


def validate(sources: list[Source]) -> None:
    """Reject duplicate or reserved skill names."""
    seen: dict[str, str] = {}
    for source in sources:
        for skill in source.skills:
            if not NAME_RE.match(skill.name):
                fail(f"bad skill name {skill.name!r} in {source.repo}")
            owner = seen.get(skill.name)
            if owner is not None:
                fail(
                    f"skill {skill.name!r} is claimed by "
                    f"{owner} and {source.repo}",
                )
            seen[skill.name] = source.repo
    if not AUTHORED.is_dir():
        return
    authored = {entry.name for entry in AUTHORED.iterdir()}
    clash = sorted(authored & seen.keys())
    if clash:
        fail("skill name collides with an authored skill: " + ", ".join(clash))


def groups(source: Source) -> dict[str | None, list[str]]:
    """Group the skills of a source by the subpath they live under.

    Returns:
        Skill names keyed by the subpath they live under.
    """
    grouped: dict[str | None, list[str]] = {}
    for skill in source.skills:
        key = skill.path if skill.path is not None else source.path
        grouped.setdefault(key, []).append(skill.name)
    return grouped


def source_url(source: Source, path: str | None) -> str:
    """Build the CLI source argument for one subpath of a repository.

    Returns:
        The source argument for the CLI.
    """
    if path:
        return f"https://github.com/{source.repo}/tree/{source.commit}/{path}"
    return f"{source.repo}#{source.commit}"


def installed(name: str) -> bool:
    """Return whether the store holds a working copy of the skill.

    Returns:
        Whether the skill's SKILL.md exists in the store.
    """
    return (STORE / name / "SKILL.md").is_file()


def store_entries() -> list[Path]:
    """List the store, tolerating a machine that has not restored yet.

    Returns:
        The store entries, or an empty list before the first restore.
    """
    return sorted(STORE.iterdir()) if STORE.is_dir() else []


def read_state() -> dict[str, dict[str, str | None]]:
    """Read which commit and subpath each installed skill came from.

    Returns:
        The recorded provenance, empty without a state file.
    """
    path = STATE if STATE.is_file() else LEGACY_STATE
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_text(path: Path, body: str) -> None:
    """Write a file atomically, skipping the write when nothing changes.

    The live manifest and lists are symlinks into the dotfiles repository.
    Resolve them before replacing so an edit reaches the tracked file instead
    of turning the symlink into a regular file.
    """
    target = path.resolve() if path.is_symlink() else path
    if target.is_file() and target.read_text(encoding="utf-8") == body:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(body, encoding="utf-8")
    temporary.replace(target)


def write_state(state: dict[str, dict[str, str | None]]) -> None:
    """Record provenance for the store, sorted to keep diffs stable."""
    body = json.dumps(dict(sorted(state.items())), indent=2)
    write_text(STATE, f"{body}\n")


def provenance(source: Source, path: str | None) -> dict[str, str | None]:
    """Describe where one source group came from.

    Returns:
        The repo, commit, and subpath of the group.
    """
    return {"repo": source.repo, "commit": source.commit, "path": path}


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


def read_global() -> list[str]:
    """Read the global exposure list.

    Returns:
        The skill names every agent gets.
    """
    return read_list(GLOBAL_LIST)


def read_agent(agent: Agent) -> list[str]:
    """Read one agent's addition list.

    Returns:
        The names added to the global set for the agent.
    """
    return read_list(LISTS / f"{agent.name}-skills.txt")


def desired(agent: Agent, global_names: list[str] | None = None) -> list[str]:
    """Return the names the agent's own directory must hold.

    Returns:
        The global names plus the agent's additions, or just the additions.
    """
    names = list(read_agent(agent))
    if agent.include_global:
        names = (
            list(global_names if global_names is not None else read_global())
            + names
        )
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
            if not installed(name):
                fail(
                    f"{name} is listed in {agent.name}-skills.txt "
                    "but not in the store"
                )
    for name in global_names:
        if not installed(name):
            fail(f"{name} is listed in global-skills.txt but not in the store")


def remove_path(path: Path) -> None:
    """Remove a directory or a symlink."""
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def sync_dir(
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
        target = STORE / name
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


def sync_exposure(*, dry_run: bool = False) -> None:
    """Apply the global and per-agent exposure lists."""
    global_names = read_global()
    agent_names = {agent.name: read_agent(agent) for agent in AGENTS}
    validate_lists(global_names, agent_names)
    sync_dir(GLOBAL_DIR, global_names, dry_run=dry_run)
    for agent in AGENTS:
        sync_dir(
            agent.directory, desired(agent, global_names), dry_run=dry_run
        )
    if dry_run:
        return
    counts = [f"global {len(global_names)}"]
    counts.extend(
        f"{agent.name} {len(effective(agent, global_names, agent_names))}"
        for agent in AGENTS
    )
    print("synced: " + ", ".join(counts))


def install(
    source: Source,
    path: str | None,
    names: list[str],
    *,
    dry_run: bool,
) -> bool:
    """Fetch one source group through the CLI into the staging directory.

    Returns:
        Whether every skill was installed.
    """
    where = source.repo + (f"/{path}" if path else "")
    if dry_run:
        print(f"would install {', '.join(names)} from {where}")
        return True
    command = [
        BUNX,
        CLI,
        "add",
        source_url(source, path),
        "-s",
        *names,
        "-g",
        "-a",
        "universal",
        "-y",
    ]
    print(f"installing {', '.join(names)} from {where}@{source.commit[:10]}")
    if subprocess.run(command, check=False).returncode != 0:
        print(f"failed: {where}", file=sys.stderr)
        return False
    return True


@contextmanager
def staging() -> object:
    """Move the global directory aside while the CLI installs into it.

    The CLI treats `~/.agents/skills` as its canonical store. The live
    directory is a link farm owned by `sync`, so it must not be written
    through. The backup is restored after the installed directories move to
    the store.

    Yields:
        Control while the global directory is held in the backup.
    """
    backup = GLOBAL_DIR.with_name("skills.bak")
    if backup.exists() or backup.is_symlink():
        remove_path(backup)
    if GLOBAL_DIR.exists() or GLOBAL_DIR.is_symlink():
        if GLOBAL_DIR.is_symlink():
            GLOBAL_DIR.unlink()
        else:
            GLOBAL_DIR.rename(backup)
    try:
        yield
    finally:
        if GLOBAL_DIR.exists() or GLOBAL_DIR.is_symlink():
            remove_path(GLOBAL_DIR)
        if backup.exists() or backup.is_symlink():
            backup.rename(GLOBAL_DIR)


def move_installed(names: list[str]) -> None:
    """Move freshly installed skills from the staging directory to the store."""
    STORE.mkdir(parents=True, exist_ok=True)
    for name in names:
        source = GLOBAL_DIR / name
        if not (source / "SKILL.md").is_file():
            fail(f"the CLI did not install {name}")
        destination = STORE / name
        remove_path(destination)
        shutil.move(str(source), str(destination))


def prune(desired_names: set[str], *, dry_run: bool) -> list[str]:
    """Remove store directories the manifest does not list.

    Symlinks are authored skills and belong to dotbot, never to this script.

    Returns:
        The removed names, or those a dry run would remove.
    """
    removed = []
    if not STORE.is_dir():
        return removed
    for entry in sorted(STORE.iterdir()):
        if (
            entry.name in desired_names
            or entry.is_symlink()
            or not entry.is_dir()
        ):
            continue
        removed.append(entry.name)
        if not dry_run:
            shutil.rmtree(entry)
    return removed


def pending_installs(
    sources: list[Source],
    state: dict[str, dict[str, str | None]],
    *,
    force: bool,
) -> list[tuple[Source, str | None, list[str]]]:
    """Return the source groups whose skills need installing.

    Returns:
        A tuple of source, subpath, and skill names for each pending group.
    """
    todo: list[tuple[Source, str | None, list[str]]] = []
    for source in sources:
        for path, names in groups(source).items():
            origin = provenance(source, path)
            pending = [
                name
                for name in names
                if force
                or not installed(name)
                or (name in state and state[name] != origin)
            ]
            if pending:
                todo.append((source, path, pending))
    return todo


def run_installs(
    todo: list[tuple[Source, str | None, list[str]]],
    state: dict[str, dict[str, str | None]],
) -> bool:
    """Install pending groups in one staging window.

    Returns:
        Whether every group installed.
    """
    if not todo:
        return True
    with staging():
        for source, path, names in todo:
            if not install(source, path, names, dry_run=False):
                return False
            for name in names:
                state[name] = provenance(source, path)
            move_installed(names)
    return True


def restore(args: argparse.Namespace) -> int:
    """Install what the manifest lists, prune the store, then sync exposure.

    Returns:
        The process exit status.
    """
    all_sources = read_manifest()
    listed = {skill.name for source in all_sources for skill in source.skills}
    sources = all_sources
    if args.repo:
        unknown = sorted(
            set(args.repo) - {source.repo for source in all_sources}
        )
        if unknown:
            fail("not in the manifest: " + ", ".join(unknown))
        sources = [
            source for source in all_sources if source.repo in args.repo
        ]

    state = read_state()
    todo = pending_installs(sources, state, force=args.force)
    if args.dry_run:
        for source, path, names in todo:
            install(source, path, names, dry_run=True)
        return 0
    if not run_installs(todo, state):
        return 1

    if not args.repo:
        removed = prune(listed, dry_run=False)
        if removed:
            print(f"removed {len(removed)} unlisted: {' '.join(removed)}")
    write_state(
        {name: value for name, value in state.items() if name in listed}
    )
    sync_exposure()
    return 0


def resolve_commit(repo: str, ref: str) -> str:
    """Resolve a ref to a commit through the remote.

    Returns:
        The commit SHA the ref points at.
    """
    url = f"https://github.com/{repo}.git"
    for candidate in (ref, f"refs/tags/{ref}"):
        result = subprocess.run(
            ["git", "ls-remote", url, candidate],
            capture_output=True,
            text=True,
            check=False,
        )
        rows = [
            line.split("\t") for line in result.stdout.splitlines() if line
        ]
        peeled = [sha for sha, name in rows if name.endswith("^{}")]
        if peeled:
            return peeled[0]
        if rows:
            return rows[0][0]
    fail(f"cannot resolve {ref} in {url}")
    return ""


def block_text(source: Source) -> str:
    """Render one manifest block.

    Returns:
        The rendered manifest block.
    """
    lines = [HEADING, f'repo = "{source.repo}"', f'hash = "{source.commit}"']
    if source.ref:
        lines.append(f'ref = "{source.ref}"')
    if source.path:
        lines.append(f'path = "{source.path}"')
    names = [skill.name for skill in source.skills]
    if len(names) == 1:
        lines.append(f'skills = ["{names[0]}"]')
    else:
        lines.append("skills = [")
        lines.extend(f'  "{name}",' for name in names)
        lines.append("]")
    return "\n".join(lines)


def split_blocks(text: str) -> tuple[str, list[str]]:
    """Split the manifest into its preamble and raw blocks.

    Match only a real block header at the start of a line. The manifest keeps
    commented-out examples as ``# [[source]]``, and splitting on the bare token
    would turn those comments into empty blocks.

    Returns:
        The preamble and the raw blocks.
    """
    parts = re.split(r"^\[\[source\]\]$", text, flags=re.MULTILINE)
    preamble = parts[0].rstrip("\n")
    return preamble, [HEADING + part.rstrip("\n") for part in parts[1:]]


def block_key(text: str) -> tuple[str, str]:
    """Sort key of a raw block: repository, then subpath.

    Returns:
        The repository and subpath that sort the block.
    """
    repo = re.search(r'^repo = "(.*)"$', text, re.MULTILINE)
    path = re.search(r'^path = "(.*)"$', text, re.MULTILINE)
    return (repo.group(1) if repo else "", path.group(1) if path else "")


def write_manifest(preamble: str, blocks: list[str]) -> None:
    """Rewrite the manifest from its parts."""
    body = "\n\n".join(blocks)
    write_text(MANIFEST, f"{preamble}\n\n{body}\n")


def add(args: argparse.Namespace) -> int:
    """Install skills from a repository and append them to the manifest.

    Returns:
        The process exit status.
    """
    sources = read_manifest()
    existing = {
        skill.name
        for source in sources
        if source.repo == args.repo
        for skill in source.skills
    }
    clash = sorted(existing & set(args.skill))
    if clash:
        fail(f"{args.repo} already lists: {', '.join(clash)}")
    source = Source(
        repo=args.repo,
        commit=resolve_commit(args.repo, args.ref or "HEAD"),
        skills=tuple(Skill(name) for name in args.skill),
        path=args.path,
        ref=args.ref,
    )
    if args.dry_run:
        print(block_text(source))
        return 0
    with staging():
        if not install(source, args.path, args.skill, dry_run=False):
            return 1
        move_installed(args.skill)
    state = read_state()
    for name in args.skill:
        state[name] = provenance(source, args.path)
    write_state(state)
    preamble, blocks = split_blocks(MANIFEST.read_text(encoding="utf-8"))
    blocks.append(block_text(source))
    blocks.sort(key=block_key)
    write_manifest(preamble, blocks)
    read_manifest()
    sync_exposure()
    print(
        f"recorded {', '.join(args.skill)} in {MANIFEST}; "
        "add the name to an exposure list to use it"
    )
    return 0


def update(args: argparse.Namespace) -> int:
    """Re-resolve the pinned commit of every block, or of the named ones.

    Returns:
        The process exit status.
    """
    preamble, blocks = split_blocks(MANIFEST.read_text(encoding="utf-8"))
    changed = 0
    for index, text in enumerate(blocks):
        repo, _ = block_key(text)
        if args.repo and repo not in args.repo:
            continue
        ref = re.search(r'^ref = "(.*)"$', text, re.MULTILINE)
        commit = resolve_commit(repo, ref.group(1) if ref else "HEAD")
        current = re.search(r'^hash = "(.*)"$', text, re.MULTILINE)
        if current is None:
            fail(f"block without hash: {repo}")
        if current.group(1) == commit:
            continue
        changed += 1
        print(f"{repo}: {current.group(1)[:10]} -> {commit[:10]}")
        blocks[index] = text.replace(current.group(0), f'hash = "{commit}"')
    if args.dry_run:
        print(f"{changed} block(s) would change")
        return 0
    if changed:
        write_manifest(preamble, blocks)
        read_manifest()
    print(f"{changed} block(s) updated")
    return 0


def show_pool(_: argparse.Namespace) -> int:
    """List store skills that are not in any exposure list.

    Returns:
        The process exit status.
    """
    sources = read_manifest()
    owner = {
        skill.name: source.repo
        for source in sources
        for skill in source.skills
    }
    exposed = set(read_global())
    for agent in AGENTS:
        exposed |= set(read_agent(agent))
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
        for entry in store_entries()
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name not in owner
    )
    if unlisted:
        print(f"in the store but not in the manifest: {' '.join(unlisted)}")
    authored = sorted(
        entry.name
        for entry in store_entries()
        if entry.is_symlink() and entry.name not in exposed
    )
    if authored:
        print(f"authored but not exposed: {' '.join(authored)}")
    return 0


def count_skills(root: Path, pattern: str = "*/SKILL.md") -> int:
    """Count skill directories below a root.

    Returns:
        The number of matching SKILL.md parents.
    """
    if not root.is_dir():
        return 0
    return len({path.parent.name for path in root.glob(pattern)})


def check_dir(directory: Path, names: list[str]) -> list[str]:
    """Check that one managed directory holds exactly the desired links.

    Returns:
        Human-readable problems.
    """
    problems = []
    wanted = set(names)
    for name in sorted(wanted):
        link = directory / name
        target = STORE / name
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


def verify(_: argparse.Namespace) -> int:
    """Check that manifest, store, and exposure lists agree.

    Returns:
        The process exit status.
    """
    sources = read_manifest()
    listed = {skill.name for source in sources for skill in source.skills}
    global_names = read_global()
    agent_names = {agent.name: read_agent(agent) for agent in AGENTS}
    problems: list[str] = []

    problems += [
        f"missing from the store: {name}"
        for name in sorted(
            set(global_names)
            | {name for names in agent_names.values() for name in names}
        )
        if not installed(name)
    ]
    problems += [
        f"in the store but not in the manifest: {entry.name}"
        for entry in store_entries()
        if entry.is_dir()
        and not entry.is_symlink()
        and entry.name not in listed
    ]
    managed = {
        entry.name
        for entry in store_entries()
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
        problems += check_dir(agent.directory, desired(agent, global_names))
    problems += check_dir(GLOBAL_DIR, global_names)
    state = read_state()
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
            HOME / ".claude/skills/synced",
            "**/SKILL.md",
        ),
        (
            "~/.claude/skills/paseo*",
            HOME / ".claude/skills",
            "paseo*/SKILL.md",
        ),
        ("~/.agents/skills/paseo*", GLOBAL_DIR, "paseo*/SKILL.md"),
        (
            "~/.codex/skills/.system",
            HOME / ".codex/skills/.system",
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


def do_sync(_: argparse.Namespace) -> int:
    """Apply the exposure lists.

    Returns:
        The process exit status.
    """
    sync_exposure()
    return 0


def do_list(args: argparse.Namespace) -> int:
    """Print the names an agent can see, or the global list.

    Returns:
        The process exit status.
    """
    global_names = read_global()
    if args.agent == "global":
        names = set(global_names)
    else:
        agent = AGENT_BY_NAME[args.agent]
        agent_names = {item.name: read_agent(item) for item in AGENTS}
        names = effective(agent, global_names, agent_names)
    for name in sorted(names):
        print(name)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The argument parser.
    """
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    restore_parser = sub.add_parser("restore", help="install the manifest")
    restore_parser.add_argument("repo", nargs="*", help="limit to these repos")
    restore_parser.add_argument("--force", action="store_true", help="refetch")
    restore_parser.add_argument("--dry-run", action="store_true")
    restore_parser.set_defaults(func=restore)

    sync_parser = sub.add_parser("sync", help="apply the exposure lists")
    sync_parser.set_defaults(func=do_sync)

    list_parser = sub.add_parser("list", help="print an agent's skill set")
    list_parser.add_argument(
        "agent",
        choices=["global", *(agent.name for agent in AGENTS)],
    )
    list_parser.set_defaults(func=do_list)

    add_parser = sub.add_parser("add", help="install and record a skill")
    add_parser.add_argument("repo")
    add_parser.add_argument("-s", "--skill", action="append", required=True)
    add_parser.add_argument("--path", help="subdirectory holding the skills")
    add_parser.add_argument(
        "--ref", help="branch or tag to resolve (default HEAD)"
    )
    add_parser.add_argument("--dry-run", action="store_true")
    add_parser.set_defaults(func=add)

    update_parser = sub.add_parser("update", help="re-resolve pinned commits")
    update_parser.add_argument("repo", nargs="*", help="limit to these repos")
    update_parser.add_argument("--dry-run", action="store_true")
    update_parser.set_defaults(func=update)

    pool_parser = sub.add_parser("pool", help="list unexposed store skills")
    pool_parser.set_defaults(func=show_pool)

    verify_parser = sub.add_parser(
        "verify", help="check manifest, store, and exposure"
    )
    verify_parser.set_defaults(func=verify)
    return parser


def main() -> int:
    """Run the requested command, restoring by default.

    Returns:
        The process exit status.
    """
    argv = sys.argv[1:]
    if not argv or argv[0].startswith("-"):
        argv = ["restore", *argv]
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
