# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Command line interface for the agent-skills package."""

from __future__ import annotations

import argparse
import sys
from typing import TYPE_CHECKING

from .install import add, restore
from .log import configure_logging
from .manifest import update
from .paths import AGENTS, Paths
from .skills import do_list, do_sync, show_pool, verify

if TYPE_CHECKING:
    from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line.

    Returns:
        The argument parser.
    """
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    restore_parser = sub.add_parser("restore", help="install the manifest")
    restore_parser.add_argument("repo", nargs="*", help="limit to these repos")
    restore_parser.add_argument(
        "--force",
        action="store_true",
        help="refetch",
    )
    restore_parser.add_argument("--dry-run", action="store_true")
    restore_parser.set_defaults(func=restore)

    sync_parser = sub.add_parser("sync", help="apply the exposure lists")
    sync_parser.set_defaults(func=do_sync)

    list_parser = sub.add_parser("list", help="print an agent's skill set")
    list_parser.add_argument(
        "agent",
        choices=["global", *(agent.name for agent in AGENTS)],
    )
    list_parser.set_defaults(func=do_list)

    add_parser = sub.add_parser("add", help="install and record a skill")
    add_parser.add_argument("repo")
    add_parser.add_argument("-s", "--skill", action="append", required=True)
    add_parser.add_argument("--path", help="subdirectory holding the skills")
    add_parser.add_argument(
        "--ref",
        help="branch or tag to resolve (default HEAD)",
    )
    add_parser.add_argument("--dry-run", action="store_true")
    add_parser.set_defaults(func=add)

    update_parser = sub.add_parser(
        "update",
        help="re-resolve pinned commits",
    )
    update_parser.add_argument("repo", nargs="*", help="limit to these repos")
    update_parser.add_argument("--dry-run", action="store_true")
    update_parser.set_defaults(func=update)

    pool_parser = sub.add_parser(
        "pool",
        help="list unexposed store skills",
    )
    pool_parser.set_defaults(func=show_pool)

    verify_parser = sub.add_parser(
        "verify",
        help="check manifest, store, and exposure",
    )
    verify_parser.set_defaults(func=verify)
    return parser


def main(
    authored_dir: Path | None = None,
    argv: list[str] | None = None,
) -> int:
    """Run the requested command, restoring by default.

    Returns:
        The process exit status.
    """
    configure_logging()
    paths = Paths.default(authored=authored_dir)
    args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    return args.func(paths, args)
