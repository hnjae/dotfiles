# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Parse and rewrite the skills.toml manifest."""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .files import fail, write_text
from .models import AuthoredGroup, Manifest, Skill, Source
from .paths import (
    ALL_AGENTS,
    COMMIT_RE,
    HEADING,
    NAME_RE,
    REPO_RE,
    Paths,
)
from .store import read_state

if TYPE_CHECKING:
    import argparse


def check_path(repo: str, path: str) -> None:
    """Reject a subpath that could escape the repository."""
    if path.startswith("/") or ".." in Path(path).parts:
        fail(f"bad path for {repo}: {path!r}")


def parse_agents(
    value: object,
    default: frozenset[str],
) -> frozenset[str]:
    """Resolve one agents selection.

    A missing value inherits ``default``. A string is either ``"*"`` or one
    agent name. A list is an allowlist. A table accepts ``include`` (default
    ``"*"``) and ``exclude``; exclusion is applied after inclusion.

    Returns:
        The resolved agent names.
    """
    if value is None:
        return default
    if isinstance(value, str):
        return _names(value, "agents")
    if isinstance(value, list):
        return frozenset(_list_names(value, "agents"))
    if isinstance(value, dict):
        unknown = sorted(set(value) - {"include", "exclude"})
        if unknown:
            fail(f"bad agents keys: {', '.join(unknown)}")
        include = value.get("include")
        base = ALL_AGENTS if include is None else _names(include, "include")
        return base - _names(value.get("exclude"), "exclude")
    fail(
        "bad agents value: expected '*', a list of agent names, "
        "or {include/exclude}"
    )
    return frozenset()


def _names(value: object, field: str) -> frozenset[str]:
    """Resolve a string or list of agent names.

    Returns:
        The resolved names.
    """
    if value is None:
        return frozenset()
    if isinstance(value, str):
        if value == "*":
            return ALL_AGENTS
        if value in ALL_AGENTS:
            return frozenset({value})
        fail(f"unknown agent {value!r} in {field}")
    if isinstance(value, list):
        return frozenset(_list_names(value, field))
    fail(f"bad {field} value: expected '*' or a list of agent names")
    return frozenset()


def _list_names(value: list[object], field: str) -> set[str]:
    """Validate a list of agent names.

    Returns:
        The validated names.
    """
    names = set()
    for entry in value:
        if not isinstance(entry, str) or entry not in ALL_AGENTS:
            fail(f"unknown agent {entry!r} in {field}")
        names.add(entry)
    return names


@dataclass(frozen=True)
class SkillContext:
    """Where and how a skills list should be resolved."""

    store_prefix: str | None = None
    wildcard_dir: Path | None = None
    allow_path: bool = True


def _skill_entries(
    entries: object,
    default_agents: frozenset[str],
    where: str,
    context: SkillContext,
) -> tuple[Skill, ...]:
    """Parse the skills list of a source or an authored group.

    Returns:
        The parsed skills.
    """
    if entries == "*":
        if context.wildcard_dir is None:
            fail("skills = '*' is only supported for [[authored]]")
        if not context.wildcard_dir.is_dir():
            fail(f"authored group not found: {context.wildcard_dir}")
        entries = sorted(
            path.parent.name
            for path in context.wildcard_dir.glob("*/SKILL.md")
        )
        if not entries:
            fail(f"no skills under {context.wildcard_dir}")
    if not isinstance(entries, list):
        fail(f"skills in {where} must be a list")
    skills = []
    for entry in entries:
        if isinstance(entry, str):
            name = entry
            path = None
            agents = default_agents
        elif isinstance(entry, dict):
            name = entry.get("name")
            if not isinstance(name, str):
                fail(f"skill without a name in {where}")
            path = entry.get("path")
            if path is not None:
                if not context.allow_path:
                    fail(f"authored skill entries cannot set path: {name}")
                check_path(where, str(path))
                path = str(path)
            agents = parse_agents(entry.get("agents"), default_agents)
        else:
            fail(f"bad skill entry in {where}")
        store_path = (
            f"{context.store_prefix}/{name}" if context.store_prefix else name
        )
        skills.append(Skill(name, agents, store_path, path))
    return tuple(skills)


def _parse_defaults(raw: dict[str, object]) -> frozenset[str]:
    """Read the default agent target set.

    Returns:
        The resolved default agent names.
    """
    block = raw.get("defaults", {})
    if not isinstance(block, dict):
        fail("defaults must be a table")
    return parse_agents(block.get("agents"), ALL_AGENTS)


def _parse_source(
    block: dict[str, object],
    defaults: frozenset[str],
    state: dict[str, dict[str, str | None]],
) -> Source:
    """Parse one upstream source block.

    Returns:
        The parsed source.
    """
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
    source_agents = parse_agents(block.get("agents"), defaults)
    raw_skills = block.get("skills", [])
    wildcard = raw_skills == "*"
    if wildcard:
        skills = tuple(
            Skill(name, source_agents, name)
            for name in sorted(
                name
                for name, origin in state.items()
                if origin.get("repo") == repo
                and origin.get("path") == path
                and origin.get("commit") == commit
            )
        )
    else:
        skills = _skill_entries(
            raw_skills,
            source_agents,
            repo,
            SkillContext(),
        )
    ref = block.get("ref")
    return Source(
        repo=repo,
        commit=commit,
        skills=skills,
        agents=source_agents,
        path=path,
        ref=None if ref is None else str(ref),
        wildcard=wildcard,
    )


def _parse_authored(
    block: dict[str, object],
    defaults: frozenset[str],
    authored_dir: Path | None,
) -> AuthoredGroup:
    """Parse one local authored group.

    Returns:
        The parsed group.
    """
    path = block.get("path")
    if path is not None:
        check_path("authored", str(path))
        path = str(path)
    group_agents = parse_agents(block.get("agents"), defaults)
    wildcard_dir = None
    if authored_dir is not None:
        wildcard_dir = authored_dir / (path or "")
    skills = _skill_entries(
        block.get("skills", []),
        group_agents,
        "authored",
        SkillContext(
            store_prefix=path,
            wildcard_dir=wildcard_dir,
            allow_path=False,
        ),
    )
    return AuthoredGroup(path=path, skills=skills, agents=group_agents)


def read_manifest(paths: Paths) -> Manifest:
    """Parse and validate skills.toml.

    Returns:
        The validated manifest.
    """
    if not paths.manifest.is_file():
        fail(f"no manifest at {paths.manifest}")
    raw = tomllib.loads(paths.manifest.read_text(encoding="utf-8"))
    defaults = _parse_defaults(raw)
    state = read_state(paths)
    sources = tuple(
        _parse_source(block, defaults, state)
        for block in raw.get("source", [])
    )
    authored_raw = raw.get("authored", [])
    if not isinstance(authored_raw, list):
        fail("authored must be an array of tables")
    authored = tuple(
        _parse_authored(block, defaults, paths.authored)
        for block in authored_raw
    )
    manifest = Manifest(
        defaults=defaults,
        sources=sources,
        authored=authored,
    )
    validate(manifest, paths.authored)
    return manifest


def _validate_sources(sources: tuple[Source, ...]) -> dict[str, str]:
    """Validate source skill names and return their owners.

    Returns:
        The repository that claims each skill name.
    """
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
    return seen


def _validate_authored(
    groups: tuple[AuthoredGroup, ...],
    authored_dir: Path | None,
) -> None:
    """Validate authored skill names and their source directories."""
    authored_seen: set[str] = set()
    for group in groups:
        for skill in group.skills:
            if not NAME_RE.match(skill.name):
                fail(f"bad authored skill name {skill.name!r}")
            if skill.name in authored_seen:
                fail(f"duplicate authored skill: {skill.name}")
            authored_seen.add(skill.name)
            if authored_dir is None:
                continue
            base = authored_dir / (group.path or "")
            if not (base / skill.name / "SKILL.md").is_file():
                fail(f"authored skill not found: {skill.name}")


def validate(manifest: Manifest, authored_dir: Path | None) -> None:
    """Reject duplicate or reserved skill names."""
    seen = _validate_sources(manifest.sources)
    _validate_authored(manifest.authored, authored_dir)
    if authored_dir is None or not authored_dir.is_dir():
        return
    authored_names = {
        entry.parent.name for entry in authored_dir.rglob("SKILL.md")
    }
    clash = sorted(authored_names & seen.keys())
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


def provenance(
    source: Source,
    path: str | None,
) -> dict[str, str | None]:
    """Describe where one source group came from.

    Returns:
        The repo, commit, and subpath of the group.
    """
    return {"repo": source.repo, "commit": source.commit, "path": path}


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


def write_manifest(paths: Paths, preamble: str, blocks: list[str]) -> None:
    """Rewrite the manifest from its parts."""
    body = "\n\n".join(blocks)
    write_text(paths.manifest, f"{preamble}\n\n{body}\n")


def update(paths: Paths, args: argparse.Namespace) -> int:
    """Re-resolve the pinned commit of every block, or of the named ones.

    Returns:
        The process exit status.
    """
    preamble, blocks = split_blocks(paths.manifest.read_text(encoding="utf-8"))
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
        write_manifest(paths, preamble, blocks)
        read_manifest(paths)
    print(f"{changed} block(s) updated")
    return 0
