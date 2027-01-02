# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Read the ``external[@<tag>].toml`` files of the modules."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

WHOLE_TREE = "."

FILE_NAME = re.compile(r"external(?:@(?P<tag>[^@.]+))?\.toml")
# A dot would make the name of a fetched tree ambiguous.
ITEM_NAME = re.compile(r"[A-Za-z0-9_-]+")
COMMIT = re.compile(r"[0-9a-f]{40}")
REQUIRED = {"url", "commit", "links"}
OPTIONAL = {"branch"}


@dataclass(frozen=True)
class External:
    """One pinned commit of a repository and the paths it supplies."""

    manifest: Path
    module: str
    tag: str
    name: str
    url: str
    commit: str
    links: tuple[tuple[str, str], ...]
    """Pairs of a path in the repository and the live path it is linked to."""
    branch: str = ""
    """The branch to follow; without one, the newest version tag."""

    def __str__(self) -> str:
        """Name the item as the command line accepts it.

        Returns:
            The module and the item name joined by a slash.
        """
        return f"{self.module}/{self.name}"


def read_externals(repo: Path) -> tuple[list[External], list[str]]:
    """Read every manifest, whatever its tag.

    Returns:
        The valid items, and one message per problem.
    """
    externals: list[External] = []
    problems: list[str] = []
    seen: dict[str, Path] = {}
    for file in sorted((repo / "modules").glob("*/external*")):
        name = file.relative_to(repo)
        match = FILE_NAME.fullmatch(file.name)
        if not match or not file.is_file():
            problems.append(f"{name}: expected external[@<tag>].toml")
            continue
        try:
            raw = tomllib.loads(file.read_text(encoding="utf-8"))
        except ValueError as error:
            problems.append(f"{name}: {error}")
            continue
        for item, table in raw.items():
            if found := list(_problems(item, table)):
                problems += [f"{name}: [{item}] {text}" for text in found]
                continue
            external = External(
                manifest=file,
                module=file.parent.name,
                tag=match["tag"] or "",
                name=item,
                url=table["url"],
                commit=table["commit"],
                links=tuple(sorted(table["links"].items())),
                branch=table.get("branch", ""),
            )
            other = seen.setdefault(str(external), file)
            if other != file:
                problems.append(f"{name}: [{item}] is also in {other.name}")
                continue
            externals.append(external)
    return externals, problems


def _problems(item: str, table: Any) -> Iterator[str]:  # ruff: ignore[any-type]
    """Check one table of a manifest.

    Yields:
        One message per problem.
    """
    if not ITEM_NAME.fullmatch(item):
        yield "the name may hold only letters, digits, '-', and '_'"
    if not isinstance(table, dict):
        yield "must be a table"
        return
    for key in sorted(REQUIRED - table.keys()):
        yield f"{key} is missing"
    for key in sorted(table.keys() - REQUIRED - OPTIONAL):
        yield f"unknown key {key}"
    url = table.get("url", "https://")
    if not isinstance(url, str) or not url.startswith("https://"):
        yield "url must start with https://"
    commit = table.get("commit", "0" * 40)
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        yield "commit must be a full hash of 40 hexadecimal digits"
    branch = table.get("branch", "main")
    if not isinstance(branch, str) or not branch:
        yield "branch must be a branch name"
    links = table.get("links", {WHOLE_TREE: ""})
    if not isinstance(links, dict) or not links:
        yield "links must map paths of the repository to live paths"
        return
    for path, live in links.items():
        if path != WHOLE_TREE and not is_plain_path(path):
            yield f"links: {path!r} is not a path inside the repository"
        if not isinstance(live, str):
            yield f"links: the live path of {path!r} must be a string"


def is_plain_path(path: str) -> bool:
    """Return whether a path is relative and has no special component.

    Returns:
        Whether every component names a file or directory.
    """
    return not {"", ".", "..", ".git"} & set(path.split("/"))
