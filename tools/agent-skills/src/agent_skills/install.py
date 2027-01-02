# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Fetch pinned skills, stage them, and update the store."""

from __future__ import annotations

import logging
import shutil
import subprocess
from contextlib import contextmanager
from typing import TYPE_CHECKING

from .files import fail, remove_path
from .manifest import (
    block_key,
    block_text,
    groups,
    provenance,
    read_manifest,
    resolve_commit,
    source_store_prefix,
    source_url,
    split_blocks,
    write_manifest,
)
from .models import Skill, Source
from .paths import BUNX, CLI, Paths
from .skills import sync_exposure
from .store import installed, prune, read_state, write_state

if TYPE_CHECKING:
    import argparse
    from collections.abc import Generator

LOGGER = logging.getLogger(__name__)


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
    LOGGER.info(
        "installing %s from %s@%s",
        ", ".join(names),
        where,
        source.commit[:10],
    )
    if subprocess.run(command, check=False).returncode != 0:
        LOGGER.error("failed: %s", where)
        return False
    return True


@contextmanager
def staging(paths: Paths) -> Generator[None, None, None]:
    """Move the global directory aside while the CLI installs into it.

    The CLI treats `~/.agents/skills` as its canonical store. The live
    directory is a link farm owned by `sync`, so it must not be written
    through. The backup is restored after the installed directories move to
    the store.

    Yields:
        Control while the global directory is held in the backup.
    """
    backup = paths.global_dir.with_name("skills.bak")
    if backup.exists() or backup.is_symlink():
        remove_path(backup)
    if paths.global_dir.exists() or paths.global_dir.is_symlink():
        if paths.global_dir.is_symlink():
            paths.global_dir.unlink()
        else:
            paths.global_dir.rename(backup)
    try:
        yield
    finally:
        if paths.global_dir.exists() or paths.global_dir.is_symlink():
            remove_path(paths.global_dir)
        if backup.exists() or backup.is_symlink():
            backup.rename(paths.global_dir)


def move_installed(
    paths: Paths,
    names: list[str],
    prefix: str,
) -> list[str]:
    """Move freshly installed skills into one source store directory.

    Returns:
        The skill names that were moved.
    """
    destination_dir = paths.store / prefix
    destination_dir.mkdir(parents=True, exist_ok=True)
    if names == ["*"]:
        names = sorted(
            entry.name
            for entry in paths.global_dir.iterdir()
            if entry.is_dir() and (entry / "SKILL.md").is_file()
        )
        if not names:
            fail("the CLI did not install any skills")
    for name in names:
        source = paths.global_dir / name
        if not (source / "SKILL.md").is_file():
            fail(f"the CLI did not install {name}")
        destination = destination_dir / name
        remove_path(destination)
        shutil.move(str(source), str(destination))
    return names


def pending_installs(
    paths: Paths,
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
        if source.wildcard:
            entries = [
                origin
                for origin in state.values()
                if origin.get("repo") == source.repo
                and origin.get("path") == source.path
            ]
            if (
                force
                or not entries
                or any(
                    origin.get("commit") != source.commit for origin in entries
                )
                or any(
                    not installed(paths, skill.store_path)
                    for skill in source.skills
                )
            ):
                todo.append((source, source.path, ["*"]))
            continue
        for path, skills in groups(source).items():
            origin = provenance(source, path)
            pending = [
                skill.name
                for skill in skills
                if force
                or not installed(paths, skill.store_path)
                or (
                    skill.store_path in state
                    and state[skill.store_path] != origin
                )
            ]
            if pending:
                todo.append((source, path, pending))
    return todo


def run_installs(
    paths: Paths,
    todo: list[tuple[Source, str | None, list[str]]],
    state: dict[str, dict[str, str | None]],
) -> bool:
    """Install pending groups in one staging window.

    Returns:
        Whether every group installed.
    """
    if not todo:
        return True
    with staging(paths):
        for source, path, names in todo:
            if not install(source, path, names, dry_run=False):
                return False
            prefix = source_store_prefix(source.repo, path)
            installed_names = move_installed(paths, names, prefix)
            for name in installed_names:
                state[f"{prefix}/{name}"] = provenance(source, path)
    return True


def restore(paths: Paths, args: argparse.Namespace) -> int:
    """Install what the manifest lists, prune the store, then sync exposure.

    Returns:
        The process exit status.
    """
    # A real restore can complete a stale inventory; a dry run cannot, so it
    # treats the current one as final.
    manifest = read_manifest(paths, check_exclusions=args.dry_run)
    all_sources = manifest.sources
    sources = list(all_sources)
    if args.repo:
        unknown = sorted(
            set(args.repo) - {source.repo for source in all_sources}
        )
        if unknown:
            fail("not in the manifest: " + ", ".join(unknown))
        sources = [
            source for source in all_sources if source.repo in args.repo
        ]

    state = read_state(paths)
    todo = pending_installs(paths, sources, state, force=args.force)
    if args.dry_run:
        for source, path, names in todo:
            install(source, path, names, dry_run=True)
        return 0
    if not run_installs(paths, todo, state):
        return 1

    write_state(paths, state)
    manifest = read_manifest(paths)
    all_sources = manifest.sources
    listed = {
        skill.store_path for source in all_sources for skill in source.skills
    }
    if not args.repo:
        removed = prune(paths, listed, dry_run=False)
        if removed:
            LOGGER.info(
                "removed %d unlisted: %s", len(removed), " ".join(removed)
            )
    write_state(
        paths,
        {
            store_path: value
            for store_path, value in state.items()
            if store_path in listed
        },
    )
    sync_exposure(paths)
    return 0


def add(paths: Paths, args: argparse.Namespace) -> int:
    """Install skills from a repository and append them to the manifest.

    Returns:
        The process exit status.
    """
    manifest = read_manifest(paths)
    sources = manifest.sources
    existing = {
        skill.name
        for source in sources
        if source.repo == args.repo
        for skill in source.skills
    }
    clash = sorted(existing & set(args.skill))
    if clash:
        fail(f"{args.repo} already lists: {', '.join(clash)}")
    prefix = source_store_prefix(args.repo, args.path)
    source = Source(
        repo=args.repo,
        commit=resolve_commit(args.repo, args.ref or "HEAD"),
        skills=tuple(
            Skill(name, manifest.defaults, f"{prefix}/{name}")
            for name in args.skill
        ),
        agents=manifest.defaults,
        path=args.path,
        ref=args.ref,
    )
    if args.dry_run:
        print(block_text(source))
        return 0
    with staging(paths):
        if not install(source, args.path, args.skill, dry_run=False):
            return 1
        installed_names = move_installed(paths, args.skill, prefix)
    state = read_state(paths)
    for name in installed_names:
        state[f"{prefix}/{name}"] = provenance(source, args.path)
    write_state(paths, state)
    preamble, blocks = split_blocks(paths.manifest.read_text(encoding="utf-8"))
    blocks.append(block_text(source))
    blocks.sort(key=block_key)
    write_manifest(paths, preamble, blocks)
    read_manifest(paths)
    sync_exposure(paths)
    print(
        f"recorded {', '.join(args.skill)} in {paths.manifest}; "
        "add the name to an exposure list to use it"
    )
    return 0
