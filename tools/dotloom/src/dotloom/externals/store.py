# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Keep one fetched tree per external in a directory outside the checkout.

``<root>/<module>/<name>`` is a symlink to ``<root>/.trees/<tree>``, and the
name of a tree holds a hash of what was requested. Whether an item is current
is therefore visible without a network or a record, and replacing the symlink
switches to another version in one step.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .git import GitError, git
from .manifest import WHOLE_TREE

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable

    from .manifest import External

WORKERS = 8
DIRECTORY = "dotfiles-externals"
"""The name of the store below ``$XDG_DATA_HOME``."""


@dataclass(frozen=True)
class Store:
    """The directory that holds the fetched trees."""

    root: Path

    @property
    def trees(self) -> Path:
        """The directory of the trees themselves."""
        return self.root / ".trees"

    def link(self, external: External) -> Path:
        """Locate the stable path of an item.

        Returns:
            The path that stays the same when the commit changes.
        """
        return self.root / external.module / external.name

    def is_current(self, external: External) -> bool:
        """Return whether exactly the requested paths and commit are there.

        Returns:
            Whether the item needs no fetch.
        """
        link = self.link(external)
        return (
            link.is_symlink()
            and str(link.readlink()) == _link_text(external)
            and link.is_dir()
        )

    def outdated(self, externals: Iterable[External]) -> list[External]:
        """List the items that an install would fetch.

        Returns:
            The items whose requested version is absent.
        """
        return [item for item in externals if not self.is_current(item)]

    @contextmanager
    def lock(self) -> Generator[None]:
        """Wait for other installs, and keep them out."""
        self.trees.mkdir(parents=True, exist_ok=True)
        with (self.root / ".lock").open("w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def install(
        self, externals: list[External]
    ) -> tuple[list[External], dict[External, str]]:
        """Fetch what is absent and remove what is not listed.

        An item that cannot be fetched keeps the version it had. The caller
        must hold the lock, because pruning removes unfinished fetches.

        Returns:
            The fetched items, and the error of each failed one.
        """
        wanted = self.outdated(externals)
        with ThreadPoolExecutor(WORKERS) as pool:
            errors = list(pool.map(self._try_fetch, wanted))
        self._prune({self.link(external) for external in externals})
        failed = {
            item: error
            for item, error in zip(wanted, errors, strict=True)
            if error
        }
        return [item for item in wanted if item not in failed], failed

    def _try_fetch(self, external: External) -> str:
        """Fetch one item.

        Returns:
            The error, empty on success.
        """
        try:
            with tempfile.TemporaryDirectory(dir=self.trees) as work:
                self._fetch(external, Path(work))
        except (GitError, OSError) as error:
            return str(error)
        return ""

    def _fetch(self, external: External, work: Path) -> None:
        """Fetch one item into a work directory, then move it into place.

        Raises:
            GitError: If a listed path is not in the commit.
        """
        paths = [path for path, _ in external.links]
        partial = WHOLE_TREE not in paths
        repository, tree = work / "git", work / "tree"
        tree.mkdir()
        git("init", "--quiet", "--bare", "--template=", str(repository))
        at = (f"--git-dir={repository}", f"--work-tree={tree}")
        git(*at, "config", "remote.origin.url", external.url)
        if partial:
            # Git then downloads only the listed files, during the checkout.
            git(*at, "config", "remote.origin.promisor", "true")
            git(*at, "config", "remote.origin.partialCloneFilter", "blob:none")
        fetch = ("fetch", "--quiet", "--depth=1", "--no-tags")
        filters = ("--filter=blob:none",) if partial else ()
        git(*at, *fetch, *filters, "origin", external.commit)
        pathspecs = paths if partial else [WHOLE_TREE]
        git(
            "--literal-pathspecs",
            *at,
            "checkout",
            "--quiet",
            external.commit,
            "--",
            *pathspecs,
            cwd=tree,
        )
        for path in paths:
            found = (tree / path).resolve()
            if not found.exists() or not found.is_relative_to(tree.resolve()):
                message = f"{path} leads to no file of the fetched tree"
                raise GitError(message)

        place = self.trees / _tree_name(external)
        if place.exists():  # Only the symlink to it is absent or different.
            shutil.rmtree(place)
        tree.rename(place)
        link = self.link(external)
        link.parent.mkdir(exist_ok=True)
        (work / "link").symlink_to(_link_text(external))
        (work / "link").replace(link)

    def _prune(self, wanted: set[Path]) -> None:
        """Remove links that are not wanted and trees without a link."""
        for directory in self.root.iterdir():
            if directory == self.trees or not directory.is_dir():
                continue
            if directory.is_symlink():  # Not ours, and it leads elsewhere.
                continue
            for link in directory.iterdir():
                if link not in wanted and link.is_symlink():
                    link.unlink()
            if not any(directory.iterdir()):
                directory.rmdir()
        used = {
            link.readlink().name
            for link in self.root.glob("*/*")
            if link.is_symlink()
        }
        for tree in self.trees.iterdir():
            if tree.name not in used:
                shutil.rmtree(tree)


def _tree_name(external: External) -> str:
    """Name the tree after everything that decides its content.

    Returns:
        A directory name.
    """
    paths = sorted(path for path, _ in external.links)
    request = json.dumps([external.url, external.commit, paths])
    digest = hashlib.sha256(request.encode()).hexdigest()[:16]
    return f"{external.module}.{external.name}.{digest}"


def _link_text(external: External) -> str:
    """Write the symlink that selects the tree of an item.

    Returns:
        The target relative to the directory of the module.
    """
    return f"../.trees/{_tree_name(external)}"
