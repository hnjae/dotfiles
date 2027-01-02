# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Read which files the modules of a repository link, seed, and set up."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .externals.manifest import is_plain_path, read_externals
from .externals.store import DIRECTORY

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from .externals.manifest import External

ROOTS = ("home", "config", "data", "bin")
KINDS = ("link", "seed", "setup")
MODULE_KEYS = ("default_paths", "link_dirs", "require_default_paths")
# They describe the file next to them and mean nothing to an application.
NEVER_LINKED = (".gitignore", ".license")

# A path that stays wrong when an XDG variable moves the directory it names.
DEFAULT_PATH = re.compile(
    r"(?:~|\$HOME|\$\{HOME\}|%h|/home/\w+)"
    r"/\.(?:config|cache|local/(?:bin|share|state))(?![\w-])"
)
COMMENT = re.compile(r"\s*(?:#|//|--|;|\*|\"\s)")
PROSE = (".cheat", ".html", ".md")


@dataclass(frozen=True, order=True)
class Target:
    """A live path, as a base directory and the path below it."""

    root: str
    path: str

    def __str__(self) -> str:
        """Name the target as the repository spells it.

        Returns:
            The root and the path joined by a slash.
        """
        return f"{self.root}/{self.path}"


@dataclass(frozen=True)
class Module:
    """One directory below ``modules/`` and its ``module.toml``."""

    name: str
    link_dirs: tuple[str, ...] = ()
    default_paths: tuple[str, ...] = ()
    require_default_paths: tuple[str, ...] = ()

    def linked_dir(self, target: Target) -> Target | None:
        """Find the directory that is linked as a whole around a target.

        Returns:
            The outermost matching directory, or None.
        """
        parts = target.path.split("/")
        for end in range(1, len(parts)):
            path = "/".join(parts[:end])
            if matches(f"{target.root}/{path}", self.link_dirs):
                return Target(target.root, path)
        return None


@dataclass
class Plan:
    """What one host gets; sources are relative to the repository."""

    links: dict[Target, str] = field(default_factory=dict)
    seeds: dict[Target, str] = field(default_factory=dict)
    externals: list[External] = field(default_factory=list)
    fetched: dict[Target, tuple[External, str]] = field(default_factory=dict)
    """Links into the tree of an external, as the item and a path in it."""
    setup: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def matches(name: str, patterns: tuple[str, ...]) -> bool:
    """Match a path against globs whose ``*`` stays within one component.

    Returns:
        Whether any pattern matches the whole path.
    """
    parts = name.split("/")
    return any(
        len(parts) == len(globs)
        and all(map(fnmatch.fnmatchcase, parts, globs))
        for globs in (pattern.split("/") for pattern in patterns)
    )


def read_hosts(repo: Path) -> dict[str, tuple[str, ...]]:
    """Read the tags of every known host.

    Returns:
        The tags keyed by host name.
    """
    raw = tomllib.loads((repo / "hosts.toml").read_text(encoding="utf-8"))
    return {name: tuple(tags) for name, tags in raw.items()}


def read_modules(repo: Path) -> dict[str, Module]:
    """Read every module and its optional ``module.toml``.

    Returns:
        The modules keyed by name.

    Raises:
        ValueError: If a ``module.toml`` holds an unknown key.
    """
    modules = {}
    for directory in sorted((repo / "modules").iterdir()):
        if not directory.is_dir():
            continue
        config = directory / "module.toml"
        raw = (
            tomllib.loads(config.read_text(encoding="utf-8"))
            if config.is_file()
            else {}
        )
        if unknown := sorted(raw.keys() - set(MODULE_KEYS)):
            message = f"{config.relative_to(repo)}: unknown key {unknown[0]}"
            raise ValueError(message)
        modules[directory.name] = Module(
            directory.name, **{key: tuple(raw[key]) for key in raw}
        )
    return modules


def list_files(repo: Path) -> list[str]:
    """List the files below ``modules/`` that Git does not ignore.

    A file that is not staged yet counts, so that a new file can be linked
    before its first commit. A nested repository is listed as its directory.

    Returns:
        The sorted paths relative to the repository.
    """
    command = ["git", "ls-files", "-z", "--cached", "--others"]
    output = subprocess.run(
        [*command, "--exclude-standard", "modules"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    names = {name.rstrip("/") for name in output.split("\0") if name}
    return sorted(name for name in names if os.path.lexists(repo / name))


def build_plan(repo: Path, tags: tuple[str, ...]) -> Plan:
    """Collect the links, seeds, and setup steps for a set of tags.

    Returns:
        The plan, with every layout error that these tags expose.
    """
    plan = Plan()
    modules = read_modules(repo)
    for name in list_files(repo):
        _, module_name, *rest = name.split("/")
        if (repo / name).is_dir() and not (repo / name).is_symlink():
            plan.errors.append(
                f"{name}: a nested repository; pin it in external.toml, "
                "or remove it with `git clean -ffd` if it was a submodule"
            )
            continue
        if not rest or module_name not in modules:
            continue
        kind, _, tag = rest[0].partition("@")
        if kind not in KINDS or (tag and tag not in tags):
            continue
        if kind == "setup":
            if len(rest) == 2:  # ruff: ignore[magic-value-comparison]
                plan.setup.append(name)
            continue
        if len(rest) < 3 or rest[1] not in ROOTS:  # ruff: ignore[magic-value-comparison]
            plan.errors.append(
                f"{name}: expected {rest[0]}/<{'|'.join(ROOTS)}>/<path>"
            )
            continue
        target = Target(rest[1], "/".join(rest[2:]))
        if kind == "seed":
            _add(plan, plan.seeds, target, name)
            continue
        if directory := modules[module_name].linked_dir(target):
            source = "/".join([*name.split("/")[:3], str(directory)])
            _add(plan, plan.links, directory, source)
        elif not name.endswith(NEVER_LINKED):
            _add(plan, plan.links, target, name)
    _add_externals(plan, repo, tags)
    plan.errors += _overlaps(plan)
    return plan


def _add_externals(plan: Plan, repo: Path, tags: tuple[str, ...]) -> None:
    """Collect the third-party code of a host and the links into it."""
    externals, problems = read_externals(repo)
    plan.errors += problems
    for external in externals:
        if external.tag and external.tag not in tags:
            continue
        plan.externals.append(external)
        for path, live in external.links:
            root, _, below = live.partition("/")
            target = Target(root, below)
            if root not in ROOTS or not is_plain_path(below):
                plan.errors.append(
                    f"{external}: {live!r} is not <{'|'.join(ROOTS)}>/<path>"
                )
            elif target in plan.fetched:
                other = plan.fetched[target][0]
                plan.errors.append(
                    f"{target}: supplied by {other} and {external}"
                )
            else:
                plan.fetched[target] = (external, path)


def _add(
    plan: Plan, table: dict[Target, str], target: Target, source: str
) -> None:
    """Record a target, or an error when another source already supplies it."""
    other = table.setdefault(target, source)
    if other != source:
        plan.errors.append(f"{target}: supplied by {other} and {source}")


def _overlaps(plan: Plan) -> Iterator[str]:
    """Find targets that have two kinds of source, or lie below another one.

    Yields:
        One message per overlap.
    """
    kinds = Counter([*plan.links, *plan.seeds, *plan.fetched])
    for target, count in kinds.items():
        if count > 1:
            yield f"{target}: supplied by more than one of link, seed, external"
        parts = target.path.split("/")
        if target.root == "data" and parts[0] == DIRECTORY:
            yield f"{target}: lies inside the store of the externals"
        for end in range(1, len(parts)):
            parent = Target(target.root, "/".join(parts[:end]))
            if parent in kinds:
                yield f"{target}: lies inside {parent}, which is one file or link"


def check_layout(repo: Path) -> list[str]:
    """Check every rule of the layout that does not need a live host.

    Returns:
        The sorted problems, empty when the layout is valid.
    """
    hosts = read_hosts(repo)
    modules = read_modules(repo)
    names = list_files(repo)
    problems = set()
    for tags in {(), *hosts.values()}:
        problems.update(build_plan(repo, tags).errors)
    known_tags = {tag for tags in hosts.values() for tag in tags}
    problems.update(_check_names(repo, names, known_tags))
    for external in read_externals(repo)[0]:
        if external.tag and external.tag not in known_tags:
            file = external.manifest.relative_to(repo)
            problems.add(f"{file}: no host in hosts.toml has this tag")
    for module in modules.values():
        problems.update(_check_module(repo, module, names))
    return sorted(problems)


def _check_names(
    repo: Path, names: list[str], known_tags: set[str]
) -> Iterator[str]:
    """Check directory names, setup programs, and committed symlinks.

    Yields:
        One message per problem.
    """
    for name in names:
        _, _, *rest = name.split("/")
        directory = rest[0] if len(rest) > 1 else ""
        kind, at, tag = directory.partition("@")
        if at and kind not in KINDS:
            yield f"{name}: unknown kind {kind}, expected {'|'.join(KINDS)}"
        if at and tag not in known_tags:
            yield f"{name}: no host in hosts.toml has the tag {tag!r}"
        path = repo / name
        if kind in KINDS and path.is_symlink():
            if not path.exists():
                yield f"{name}: broken symlink"
            elif path.readlink().is_absolute() or not (
                path.resolve().is_relative_to(repo.resolve())
            ):
                yield f"{name}: symlink out of the repository"
        if not directory and rest and rest[0].partition("@")[0] in KINDS:
            yield f"{name}: must be a directory"
        if kind != "setup":
            continue
        if len(rest) > 2:  # ruff: ignore[magic-value-comparison]
            yield f"{name}: a setup directory holds only programs"
        elif not os.access(path, os.X_OK):
            yield f"{name}: not executable"


def _check_module(
    repo: Path, module: Module, names: list[str]
) -> Iterator[str]:
    """Check the globs of a ``module.toml`` and its default-path lists.

    Yields:
        One message per problem.
    """
    config = f"modules/{module.name}/module.toml"
    linked = {}
    for name in names:
        _, module_name, *rest = name.split("/")
        if (
            module_name == module.name
            and len(rest) > 2  # ruff: ignore[magic-value-comparison]
            and rest[0].partition("@")[0] in {"link", "seed"}
        ):
            linked["/".join(rest[1:])] = repo / name
    parents = {
        "/".join(path.split("/")[:end])
        for path in linked
        for end in range(1, path.count("/") + 1)
    }
    for pattern in module.link_dirs:
        if not any(matches(parent, (pattern,)) for parent in parents):
            yield f"{config}: link_dirs matches no directory: {pattern}"

    declared = module.default_paths + module.require_default_paths
    used = {path for path, file in linked.items() if _names_default(file)}
    for path in sorted(used):
        if not matches(path, declared):
            yield (
                f"{linked[path].relative_to(repo)}: names a default XDG path; "
                f"use the variable or list {path!r} in {config}"
            )
    for pattern in declared:
        if not any(matches(path, (pattern,)) for path in used):
            yield f"{config}: no default XDG path in {pattern}"


def _names_default(file: Path) -> bool:
    """Look for a default XDG path in a file that an application reads.

    Prose and comments are left out, and so is a line that also names the
    variable, as ``${XDG_CONFIG_HOME:-$HOME/.config}`` does.

    Returns:
        Whether the file depends on a default location.
    """
    if file.suffix in PROSE or file.is_symlink() or not file.is_file():
        return False
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return False
    return any(
        DEFAULT_PATH.search(line)
        and "XDG_" not in line
        and not COMMENT.match(line)
        for line in lines
    )
