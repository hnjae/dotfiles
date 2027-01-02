# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Compare a plan with a home directory and bring the home directory to it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from .externals.store import Store
    from .layout import Plan, Target

DEFAULT_ROOTS = {
    "home": ("HOME", ""),
    "config": ("XDG_CONFIG_HOME", ".config"),
    "data": ("XDG_DATA_HOME", ".local/share"),
    "bin": ("XDG_BIN_HOME", ".local/bin"),
}


class ConflictError(Exception):
    """A live path holds something that this program must not remove."""


@dataclass(frozen=True)
class Roots:
    """The base directories of one user."""

    paths: dict[str, Path]
    state: Path
    moved: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Roots:
        """Resolve the base directories from the environment.

        The XDG specification says to ignore an empty or relative value.

        Returns:
            The base directories, and the variables that move one of them.
        """
        home = Path(env["HOME"])
        moved = []

        def resolve(variable: str, default: str) -> Path:
            value = env.get(variable, "")
            if not Path(value).is_absolute():
                return home / default
            if Path(value) != home / default:
                moved.append(variable)
            return Path(value)

        paths = {
            root: home if root == "home" else resolve(variable, default)
            for root, (variable, default) in DEFAULT_ROOTS.items()
        }
        state = resolve("XDG_STATE_HOME", ".local/state") / "dotfiles"
        resolve("XDG_CACHE_HOME", ".cache")
        return cls(paths, state, tuple(moved))

    def live(self, target: Target) -> Path:
        """Locate a target in this home directory.

        Returns:
            The absolute live path.
        """
        return self.paths[target.root] / target.path


@dataclass
class Sync:
    """One run that compares, and when ``write`` is set also changes."""

    repo: Path
    roots: Roots
    store: Store
    write: bool
    failed: set[Path] = field(default_factory=set)
    """Store paths whose old version, and the links into it, must stay."""
    changes: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    opened: set[Path] = field(default_factory=set)
    supplied: set[str] = field(default_factory=set)
    recorded: dict[str, str] = field(default_factory=dict)

    def run(self, plan: Plan) -> None:
        """Remove stale links, then create links and seeds."""
        self.supplied = {*plan.links.values(), *plan.seeds.values()}
        wanted = {
            self.roots.live(target): self.repo / source
            for target, source in plan.links.items()
        }
        for target, (external, path) in plan.fetched.items():
            live = self.roots.live(target)
            wanted[live] = self.store.link(external) / path
        state_file = self.roots.state / "links.json"
        recorded = self.recorded = self._read_record(state_file)
        self._remove_stale(wanted, recorded)
        for live, source in sorted(wanted.items()):
            self._attempt(self._link, live, source)
        for target, source in sorted(plan.seeds.items()):
            self._attempt(
                self._seed, self.roots.live(target), self.repo / source
            )
        if self.write:
            # A stale link that had to stay must be found again next time.
            links = {
                **{Path(live): Path(text) for live, text in recorded.items()},
                **wanted,
            }
            current = {
                str(live): str(source)
                for live, source in links.items()
                if points_to(live, source)
            }
            if current != recorded:
                state_file.parent.mkdir(parents=True, exist_ok=True)
                body = json.dumps(current, indent=2, sort_keys=True)
                partial = state_file.with_suffix(".tmp")
                partial.write_text(f"{body}\n", encoding="utf-8")
                partial.replace(state_file)

    def _read_record(self, state_file: Path) -> dict[str, str]:
        """Read the links of the last run.

        Without a readable record only dead links can be found, so the damage
        is reported and the next write replaces the file.

        Returns:
            The link texts keyed by live path.
        """
        try:
            return json.loads(state_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except ValueError:
            self.changes.append(f"replace the damaged record {state_file}")
            return {}

    def _attempt(
        self, action: Callable[[Path, Path], None], live: Path, source: Path
    ) -> None:
        """Run one action and keep its conflict for the report."""
        try:
            action(live, source)
        except ConflictError as error:
            # One directory in the way stops every link below it.
            if str(error) not in self.conflicts:
                self.conflicts.append(str(error))

    def _remove_stale(
        self, wanted: dict[Path, Path], recorded: dict[str, str]
    ) -> None:
        """Remove links that the repository no longer supplies.

        The recorded links cover every directory. Dead links into the
        repository are also searched for in every directory above a wanted
        link, because a link can predate the record.
        """
        stale = {
            Path(live)
            for live, source in recorded.items()
            if Path(live) not in wanted
            and points_to(Path(live), Path(source))
            and not self.failed & {Path(source), *Path(source).parents}
        }
        home = self.roots.paths["home"]
        directories = {
            parent
            for live in wanted
            for parent in live.parents
            if parent.is_relative_to(home) or parent == live.parent
        }
        directories.update(self.roots.paths.values())
        for directory in directories:
            if not directory.is_dir() or self._into_repo(directory.resolve()):
                continue
            for entry in directory.iterdir():
                if (
                    entry not in wanted
                    and entry.is_symlink()
                    and not entry.exists()
                    and self._is_ours(entry)
                ):
                    stale.add(entry)
        # _open_parent handles a link that is now a directory of links.
        for live in sorted(stale - directories):
            self._attempt(self._remove, live, live)

    def _remove(self, live: Path, _source: Path) -> None:
        """Remove one stale link and the directories that it leaves empty."""
        self._unlink_ours(live)
        self.changes.append(f"remove {live}")
        if self.write:
            self._prune(live.parent)

    def _prune(self, directory: Path) -> None:
        """Remove empty directories, up to a base or a symlinked directory."""
        bases = {*self.roots.paths.values(), self.roots.paths["home"]}
        while (
            directory not in bases
            and not directory.is_symlink()
            and not any(directory.iterdir())
        ):
            directory.rmdir()
            directory = directory.parent

    def _into_repo(self, path: Path) -> bool:
        """Return whether a path lies inside the repository.

        Returns:
            Whether the repository is the path or one of its parents.
        """
        return path.is_relative_to(self.repo)

    def _is_ours(self, link: Path) -> bool:
        """Return whether this program made a symlink.

        Returns:
            Whether it is recorded, or its target, read without following it,
            is inside the repository or the store.
        """
        text = str(link.readlink())
        if self.recorded.get(str(link)) == text:
            return True
        target = Path(os.path.normpath(link.parent / text))
        return self._into_repo(target) or target.is_relative_to(
            self.store.root
        )

    def _unlink_ours(self, link: Path) -> None:
        """Remove one of our links unless a program stored files behind it.

        Raises:
            ConflictError: If its target holds files that Git does not track.
        """
        directory = Path(os.path.normpath(link.parent / link.readlink()))
        if (
            self._into_repo(directory)
            and directory.is_dir()
            and (files := self._untracked(directory))
        ):
            message = (
                f"{link} links to {directory}, where a program stored "
                f"{len(files)} files, such as {files[0]}; move them out first"
            )
            raise ConflictError(message)
        if self.write:
            link.unlink()

    def _untracked(self, directory: Path) -> list[str]:
        """List the files that Git does not track, including ignored ones.

        A file of the plan is left out: it is configuration that is not staged
        yet. So is a former submodule, which has its own repository.

        Returns:
            The paths relative to the repository.
        """
        if (directory / ".git").exists():
            return []
        output = subprocess.run(
            ["git", "ls-files", "-z", "--others", "--", str(directory)],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        names = {name for name in output.split("\0") if name}
        return sorted(names - self.supplied)

    def _open_parent(self, live: Path) -> bool:
        """Make every directory above a live path a real one.

        Returns:
            Whether the directory exists now; False only in a dry run.

        Raises:
            ConflictError: If a file is in the way.
        """
        base = max(
            (p for p in self.roots.paths.values() if live.is_relative_to(p)),
            key=lambda path: len(path.parts),
        )
        parents = [p for p in live.parents if p.is_relative_to(base)]
        for parent in reversed(parents):
            if parent in self.opened:
                return False
            if (
                parent != base
                and parent.is_symlink()
                and self._is_ours(parent)
            ):
                self._unlink_ours(parent)
                self.changes.append(f"open {parent}")
                if not self.write:
                    self.opened.add(parent)
                    return False
            if not parent.is_dir():
                if os.path.lexists(parent):
                    message = f"{parent} is not a directory"
                    raise ConflictError(message)
                if not self.write:
                    return False
                parent.mkdir(parents=True)
        return True

    def _link(self, live: Path, source: Path) -> None:
        """Link one path.

        Raises:
            ConflictError: If the live path holds something else, or there is
                nothing to link to because a fetch failed.
        """
        if self.write and not source.exists():
            message = f"{live} is not linked: {source} does not exist"
            raise ConflictError(message)
        if self._open_parent(live) and os.path.lexists(live):
            if points_to(live, source):
                return
            if not live.is_symlink() or not self._is_ours(live):
                message = (
                    f"{live} is not our link; compare it with {source}, "
                    "then remove it"
                )
                raise ConflictError(message)
            self._unlink_ours(live)
        self.changes.append(f"link {live}")
        if self.write:
            live.symlink_to(source)

    def _seed(self, live: Path, source: Path) -> None:
        """Copy an initial file unless the live path exists."""
        if self._open_parent(live) and os.path.lexists(live):
            return
        self.changes.append(f"seed {live}")
        if self.write:
            shutil.copyfile(source, live)


def points_to(link: Path, source: Path) -> bool:
    """Return whether a path is a symlink to exactly this source.

    Returns:
        Whether the stored link text equals the source.
    """
    return link.is_symlink() and str(link.readlink()) == str(source)
