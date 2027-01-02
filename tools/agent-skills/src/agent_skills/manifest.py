# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Parse and rewrite the skills.toml manifest."""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal

from .files import fail, fail_config, warn, write_text
from .models import AuthoredGroup, Manifest, Skill, Source
from .paths import (
    ALL_AGENTS,
    COMMIT_RE,
    HEADING,
    NAME_RE,
    REPO_RE,
    SOURCES,
    Paths,
    visible_agents,
)
from .store import read_state

if TYPE_CHECKING:
    import argparse


def check_path(repo: str, path: str) -> None:
    """Reject a subpath that could escape the repository."""
    if path.startswith("/") or ".." in Path(path).parts:
        fail_config(f"bad path for {repo}: {path!r}")


def source_store_prefix(repo: str, subpath: str | None) -> str:
    """Return the store directory that holds one source subpath.

    Returns:
        The store-relative prefix, ``sources/<owner>/<repo>/<subpath>``.
    """
    owner, name = repo.split("/", 1)
    parts = [SOURCES, owner, name]
    if subpath:
        parts.extend(PurePosixPath(subpath).parts)
    return "/".join(parts)


def _store_path(repo: str, subpath: str | None, name: str) -> str:
    """Return the namespaced store path of one source skill.

    Returns:
        The store-relative path.
    """
    return f"{source_store_prefix(repo, subpath)}/{name}"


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
            fail_config(f"bad agents keys: {', '.join(unknown)}")
        include = value.get("include")
        base = ALL_AGENTS if include is None else _names(include, "include")
        return base - _names(value.get("exclude"), "exclude")
    fail_config(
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
        fail_config(f"unknown agent {value!r} in {field}")
    if isinstance(value, list):
        return frozenset(_list_names(value, field))
    fail_config(f"bad {field} value: expected '*' or a list of agent names")
    return frozenset()


def _list_names(value: list[object], field: str) -> set[str]:
    """Validate a list of agent names.

    Returns:
        The validated names.
    """
    names = set()
    for entry in value:
        if not isinstance(entry, str) or entry not in ALL_AGENTS:
            fail_config(f"unknown agent {entry!r} in {field}")
        names.add(entry)
    return names


@dataclass(frozen=True)
class SkillContext:
    """Where and how an explicit skills list should be resolved."""

    store_prefix: str | None = None
    allow_path: bool = True


def _selection(
    value: object,
    where: str,
) -> tuple[bool, tuple[str, ...]]:
    """Read a skills selection.

    ``"*"`` and ``{ exclude = [...] }`` select every skill a source or group
    offers. Any other value is an explicit list.

    Returns:
        Whether the value selects everything, and the excluded names.
    """
    if value == "*":
        return True, ()
    if not isinstance(value, dict):
        return False, ()
    unknown = sorted(set(value) - {"exclude"})
    if unknown:
        fail_config(f"bad skills keys in {where}: {', '.join(unknown)}")
    raw = value.get("exclude", [])
    if not isinstance(raw, list):
        fail_config(f"skills.exclude in {where} must be a list")
    excluded = set()
    for name in raw:
        if not isinstance(name, str) or not NAME_RE.match(name):
            fail_config(
                f"bad skill name {name!r} in skills.exclude of {where}"
            )
        excluded.add(name)
    return True, tuple(sorted(excluded))


def _wildcard_skills(
    names: list[str],
    exclude: tuple[str, ...],
    default_agents: frozenset[str],
    store_prefix: str | None,
) -> tuple[Skill, ...]:
    """Resolve an all-minus-exclusions selection.

    Excluded skills stay in the manifest with no agent targets: their store
    copies stay installed and pruned only when the block stops selecting
    them, and removing an exclusion takes effect without a refetch.

    Returns:
        The resolved skills.
    """
    excluded = set(exclude)
    return tuple(
        Skill(
            name,
            frozenset() if name in excluded else default_agents,
            f"{store_prefix}/{name}" if store_prefix else name,
        )
        for name in names
    )


def _skill_entries(
    entries: object,
    default_agents: frozenset[str],
    where: str,
    context: SkillContext,
) -> tuple[Skill, ...]:
    """Parse an explicit skills list.

    Returns:
        The parsed skills.
    """
    if not isinstance(entries, list):
        fail_config(
            f"skills in {where} must be a list, '*', or {{ exclude = [...] }}"
        )
    skills = []
    for entry in entries:
        if isinstance(entry, str):
            name = entry
            path = None
            agents = default_agents
        elif isinstance(entry, dict):
            name = entry.get("name")
            if not isinstance(name, str):
                fail_config(f"skill without a name in {where}")
            path = entry.get("path")
            if path is not None:
                if not context.allow_path:
                    fail_config(
                        f"authored skill entries cannot set path: {name}"
                    )
                check_path(where, str(path))
                path = str(path)
            agents = parse_agents(entry.get("agents"), default_agents)
        else:
            fail_config(f"bad skill entry in {where}")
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
        fail_config("defaults must be a table")
    return parse_agents(block.get("agents"), ALL_AGENTS)


def _parse_source(
    block: dict[str, object],
    defaults: frozenset[str],
    state: dict[str, dict[str, str | None]],
    *,
    check_exclusions: bool,
) -> Source:
    """Parse one upstream source block.

    Returns:
        The parsed source.
    """
    repo = str(block.get("repo", ""))
    if not REPO_RE.match(repo):
        fail_config(f"bad repo {repo!r}; expected owner/name")
    commit = str(block.get("hash", ""))
    if not COMMIT_RE.match(commit):
        fail_config(f"bad hash for {repo}: {commit!r}")
    path = block.get("path")
    if path is not None:
        check_path(repo, str(path))
        path = str(path)
    source_agents = parse_agents(block.get("agents"), defaults)
    raw_skills = block.get("skills", [])
    select_all, exclude = _selection(raw_skills, repo)
    if select_all:
        names = sorted(
            {
                store_path.rsplit("/", 1)[-1]
                for store_path, origin in state.items()
                if origin.get("repo") == repo
                and origin.get("path") == path
                and origin.get("commit") == commit
            }
        )
        if check_exclusions and names:
            missing = sorted(set(exclude) - set(names))
            if missing:
                location = f"{repo}/{path}" if path else repo
                fail_config(
                    f"no skill named {missing[0]!r} in {location}"
                    f"@{commit[:10]}; run restore --force to refetch"
                )
        skills = _wildcard_skills(
            names,
            exclude,
            source_agents,
            source_store_prefix(repo, path),
        )
    else:
        skills = tuple(
            replace(
                skill,
                store_path=_store_path(
                    repo,
                    skill.path if skill.path is not None else path,
                    skill.name,
                ),
            )
            for skill in _skill_entries(
                raw_skills,
                source_agents,
                repo,
                SkillContext(),
            )
        )
    ref = block.get("ref")
    return Source(
        repo=repo,
        commit=commit,
        skills=skills,
        agents=source_agents,
        path=path,
        ref=None if ref is None else str(ref),
        wildcard=select_all,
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
        if PurePosixPath(path).parts[:1] == (SOURCES,):
            fail_config(
                f"authored path {path!r} is inside the reserved "
                f"{SOURCES!r} store namespace"
            )
    group_agents = parse_agents(block.get("agents"), defaults)
    raw_skills = block.get("skills", [])
    select_all, exclude = _selection(raw_skills, "authored")
    if select_all:
        if authored_dir is None:
            fail_config(
                "cannot resolve a wildcard authored group without the "
                "authored directory"
            )
        wildcard_dir = authored_dir / (path or "")
        if not wildcard_dir.is_dir():
            fail_config(f"authored group not found: {wildcard_dir}")
        names = sorted(
            entry.parent.name for entry in wildcard_dir.glob("*/SKILL.md")
        )
        if not names:
            fail_config(f"no skills under {wildcard_dir}")
        missing = sorted(set(exclude) - set(names))
        if missing:
            fail_config(
                f"no skill named {missing[0]!r} in authored group "
                f"{path or '.'}"
            )
        skills = _wildcard_skills(names, exclude, group_agents, path)
    else:
        skills = _skill_entries(
            raw_skills,
            group_agents,
            "authored",
            SkillContext(store_prefix=path, allow_path=False),
        )
    return AuthoredGroup(path=path, skills=skills, agents=group_agents)


def read_manifest(
    paths: Paths,
    *,
    check_exclusions: bool = True,
    names: Literal["skip", "warn", "error"] = "skip",
) -> Manifest:
    """Parse and validate skills.toml.

    An exclusion can only be checked against the installed inventory, which
    is empty or partial before a source is fetched. ``restore`` passes
    ``check_exclusions=False`` for its pre-install parse so that a stale
    inventory cannot block the fetch that completes it; the parse after the
    fetch checks them.

    A name that two places expose to one agent leaves the agent with an
    ambiguous skill but breaks no link, since the copies sit in different
    directories. ``names`` chooses whether to ignore it, warn, or fail;
    only ``verify`` fails.

    Returns:
        The validated manifest.
    """
    if not paths.manifest.is_file():
        fail_config(f"no manifest at {paths.manifest}")
    raw = tomllib.loads(paths.manifest.read_text(encoding="utf-8"))
    defaults = _parse_defaults(raw)
    state = read_state(paths)
    sources = tuple(
        _parse_source(
            block,
            defaults,
            state,
            check_exclusions=check_exclusions,
        )
        for block in raw.get("source", [])
    )
    authored_raw = raw.get("authored", [])
    if not isinstance(authored_raw, list):
        fail_config("authored must be an array of tables")
    authored = tuple(
        _parse_authored(block, defaults, paths.authored)
        for block in authored_raw
    )
    manifest = Manifest(
        defaults=defaults,
        sources=sources,
        authored=authored,
    )
    conflicts = validate(manifest, paths.authored)
    for conflict in conflicts:
        if names == "error":
            fail_config(conflict)
        if names == "warn":
            warn(conflict)
    return manifest


def _validate_names(entries: list[tuple[Skill, str]]) -> list[str]:
    """Reject malformed names, then list names two places expose to one agent.

    Returns:
        One message per name that an agent would see from two places.
    """
    seen: dict[str, list[tuple[Skill, str]]] = {}
    store_paths: dict[str, str] = {}
    for skill, owner in entries:
        if not NAME_RE.match(skill.name):
            fail_config(f"bad skill name {skill.name!r} in {owner}")
        claimed = store_paths.get(skill.store_path)
        if claimed is not None:
            fail_config(
                f"store path {skill.store_path!r} is claimed by "
                f"{claimed} and {owner}"
            )
        store_paths[skill.store_path] = owner
        seen.setdefault(skill.name, []).append((skill, owner))
    conflicts: list[str] = []
    for name, copies in seen.items():
        for index, (left, left_owner) in enumerate(copies):
            left_agents = visible_agents(left.agents)
            for right, right_owner in copies[index + 1 :]:
                shared = left_agents & visible_agents(right.agents)
                if shared:
                    conflicts.append(
                        f"skill {name!r} from {left_owner} and "
                        f"{right_owner} is visible to "
                        f"{', '.join(sorted(shared))}"
                    )
    return conflicts


def _validate_authored(
    groups: tuple[AuthoredGroup, ...],
    authored_dir: Path | None,
) -> None:
    """Validate that authored skills exist and stay out of the namespace."""
    for group in groups:
        for skill in group.skills:
            if skill.store_path.split("/", 1)[0] == SOURCES:
                fail_config(
                    f"authored skill {skill.name!r} uses the reserved "
                    f"{SOURCES!r} store namespace"
                )
            if authored_dir is None:
                continue
            base = authored_dir / (group.path or "")
            if not (base / skill.name / "SKILL.md").is_file():
                fail_config(f"authored skill not found: {skill.name}")


def validate(manifest: Manifest, authored_dir: Path | None) -> list[str]:
    """Reject an unusable manifest.

    Returns:
        The names that two places would expose to the same agent.
    """
    entries = [
        (skill, source.repo)
        for source in manifest.sources
        for skill in source.skills
    ]
    entries.extend(
        (skill, f"authored/{group.path}" if group.path else "authored")
        for group in manifest.authored
        for skill in group.skills
    )
    conflicts = _validate_names(entries)
    _validate_authored(manifest.authored, authored_dir)
    return conflicts


def groups(source: Source) -> dict[str | None, list[Skill]]:
    """Group the skills of a source by the subpath they live under.

    Returns:
        The skills keyed by the subpath they live under.
    """
    grouped: dict[str | None, list[Skill]] = {}
    for skill in source.skills:
        key = skill.path if skill.path is not None else source.path
        grouped.setdefault(key, []).append(skill)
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
            fail_config(f"block without hash: {repo}")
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
