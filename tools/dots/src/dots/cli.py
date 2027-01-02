# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Command line of the dotfiles linker."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
from contextlib import nullcontext
from typing import TYPE_CHECKING

from externals.store import DIRECTORY, Store

from .layout import Plan, build_plan, check_layout, read_hosts, read_modules
from .live import Roots, Sync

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
    parser = argparse.ArgumentParser(prog="dots", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check the layout of the repository")
    status = sub.add_parser(
        "status", help="show how this home directory differs"
    )
    install = sub.add_parser("install", help="link, seed, and run setup")
    install.add_argument(
        "--skip-setup", action="store_true", help="do not run setup programs"
    )
    for command in (status, install):
        command.add_argument(
            "--host", default=platform.node(), help="use the tags of HOST"
        )
    return parser


def check(repo: Path) -> int:
    """Report every problem of the layout.

    Returns:
        The process exit status.
    """
    problems = check_layout(repo)
    for problem in problems:
        log("ERR", problem)
    return 1 if problems else 0


def check_roots(repo: Path, roots: Roots) -> bool:
    """Report the files that do not follow a moved XDG directory.

    Returns:
        Whether the install may go on.
    """
    if not roots.moved:
        return True
    variables = ", ".join(roots.moved)
    allowed = True
    for module in read_modules(repo).values():
        for path in module.default_paths:
            log("WARNING", f"{path} names default paths; {variables} differs")
        for path in module.require_default_paths:
            log(
                "ERR",
                f"{path} protects only default paths; {variables} differs",
            )
            allowed = False
    return allowed


def sync_externals(sync: Sync, plan: Plan) -> bool:
    """Fetch the third-party code of a host, or report what is not fetched.

    Returns:
        Whether every item is there now.
    """
    if not sync.write:
        outdated = sync.store.outdated(plan.externals)
        for external in outdated:
            log("INFO", f"would fetch {external}")
        return not outdated
    fetched, failed = sync.store.install(plan.externals)
    sync.failed = {sync.store.link(external) for external in failed}
    for external in fetched:
        log("INFO", f"fetch {external}")
    for external, error in failed.items():
        log("ERR", f"cannot fetch {external}: {error}")
    return not failed


def run_setup(repo: Path, plan: Plan) -> bool:
    """Run every setup program, going on after a failure.

    Returns:
        Whether all of them succeeded.
    """
    succeeded = True
    for name in plan.setup:
        log("INFO", f"running {name}")
        module = repo / "modules" / name.split("/")[1]
        try:
            subprocess.run([repo / name], cwd=module, check=True)
        except (OSError, subprocess.CalledProcessError) as error:
            log("ERR", f"{name} failed: {error}")
            succeeded = False
    return succeeded


def main(repo: Path, argv: list[str] | None = None) -> int:
    """Run the requested command.

    Returns:
        The process exit status: 1 for a problem, a conflict, a failed setup
        program or fetch, or, with ``status``, any difference.
    """
    args = build_parser().parse_args(argv)
    if args.command == "check":
        return check(repo)

    hosts = read_hosts(repo)
    if args.host not in hosts:
        log("WARNING", f"{args.host} is not in hosts.toml; using no tags")
    plan = build_plan(repo, hosts.get(args.host, ()))
    for error in plan.errors:
        log("ERR", error)
    roots = Roots.from_env(os.environ)
    if plan.errors or not check_roots(repo, roots):
        return 1

    write = args.command == "install"
    store = Store(roots.paths["data"] / DIRECTORY)
    sync = Sync(repo, roots, store, write)
    with store.lock() if write else nullcontext():
        complete = sync_externals(sync, plan)
        sync.run(plan)
    for change in sync.changes:
        log("INFO", change if write else f"would {change}")
    for conflict in sync.conflicts:
        log("ERR", conflict)
    if not sync.changes and not sync.conflicts:
        log("INFO", "links and seeds are up to date")
    if not write:
        return 0 if complete and not sync.changes and not sync.conflicts else 1
    succeeded = args.skip_setup or run_setup(repo, plan)
    return 0 if complete and succeeded and not sync.conflicts else 1
