# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Maintain the manifests of third-party code; `./dots install` fetches it."""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from .git import GitError
from .manifest import External, read_externals
from .update import newest, pin

if TYPE_CHECKING:
    from pathlib import Path


def log(level: str, message: str) -> None:
    """Print one message to standard error."""
    print(f"{level}: {message}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The argument parser.
    """
    parser = argparse.ArgumentParser(prog="externals", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check every manifest without a network")
    update = sub.add_parser(
        "update", help="pin the newest version tag, or the head of `branch`"
    )
    update.add_argument(
        "names", nargs="*", metavar="module/name", help="default: every item"
    )
    return parser


def update(externals: list[External]) -> bool:
    """Pin the newest version of each item.

    Returns:
        Whether every remote answered.
    """

    def look(external: External) -> tuple[str, str] | GitError:
        try:
            return newest(external)
        except GitError as error:
            return error

    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(look, externals))
    succeeded = True
    for external, answer in zip(externals, answers, strict=True):
        if isinstance(answer, GitError):
            log("ERR", f"{external}: {answer}")
            succeeded = False
            continue
        commit, ref = answer
        if commit == external.commit:
            log("INFO", f"{external}: {ref} is pinned")
            continue
        pin(external, commit)
        log("INFO", f"{external}: {external.commit[:12]} -> {ref} {commit}")
        if external.url.startswith("https://github.com/"):
            page = external.url.removesuffix(".git")
            log("INFO", f"  {page}/compare/{external.commit}...{commit}")
    return succeeded


def main(repo: Path, argv: list[str] | None = None) -> int:
    """Run the requested command.

    Returns:
        The process exit status: 1 for an invalid manifest or a remote that
        does not answer, 2 for an unknown name.
    """
    args = build_parser().parse_args(argv)
    externals, problems = read_externals(repo)
    for problem in problems:
        log("ERR", problem)
    if problems:
        return 1
    if args.command == "check":
        return 0
    if unknown := set(args.names) - {str(item) for item in externals}:
        log("ERR", f"no such item: {', '.join(sorted(unknown))}")
        return 2
    chosen = [x for x in externals if not args.names or str(x) in args.names]
    return 0 if update(chosen) else 1
