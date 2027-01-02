# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Link the dotfiles modules and the third-party code that they pin."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from typing import TYPE_CHECKING

from .externals.git import GitError
from .externals.manifest import External, read_externals
from .externals.store import DIRECTORY, Store
from .externals.update import newest, pin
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
    parser = argparse.ArgumentParser(prog="dotloom", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check the layout of the repository")
    status = sub.add_parser(
        "status", help="show how this home directory differs"
    )
    install = sub.add_parser(
        "install", help="fetch, link, seed, and run setup"
    )
    install.add_argument(
        "--skip-setup", action="store_true", help="do not run setup programs"
    )
    for command in (status, install):
        command.add_argument(
            "--host", default=platform.node(), help="use the tags of HOST"
        )
    update = sub.add_parser(
        "update",
        help="pin the newest third-party code: the newest version tag, or the "
        "head of `branch`",
    )
    update.add_argument(
        "names", nargs="*", metavar="module/name", help="default: every item"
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


def update(repo: Path, names: list[str]) -> int:
    """Pin the newest version of each item.

    Returns:
        The process exit status: 1 for an invalid manifest or a remote that
        does not answer, 2 for an unknown name.
    """
    externals, problems = read_externals(repo)
    for problem in problems:
        log("ERR", problem)
    if problems:
        return 1
    if unknown := set(names) - {str(item) for item in externals}:
        log("ERR", f"no such item: {', '.join(sorted(unknown))}")
        return 2
    chosen = [x for x in externals if not names or str(x) in names]

    def look(external: External) -> tuple[str, str] | GitError:
        try:
            return newest(external)
        except GitError as error:
            return error

    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(look, chosen))
    succeeded = True
    for external, answer in zip(chosen, answers, strict=True):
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
    return 0 if succeeded else 1


def main(repo: Path, argv: list[str] | None = None) -> int:
    """Run the requested command.

    Returns:
        The process exit status: 1 for a problem, a conflict, a failed setup
        program or fetch, or, with ``status``, any difference; 2 for wrong
        arguments.
    """
    args = build_parser().parse_args(argv)
    if args.command == "check":
        return check(repo)
    if args.command == "update":
        return update(repo, args.names)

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
