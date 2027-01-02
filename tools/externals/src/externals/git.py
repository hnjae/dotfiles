# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Run Git so that it never prompts, hangs, or touches another repository."""

from __future__ import annotations

import os
import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

TIMEOUT = 300
SETTINGS = (
    "core.hooksPath=/dev/null",
    # The user's settings for their own files must not change fetched ones.
    "core.attributesFile=/dev/null",
    "core.autocrlf=false",
    "credential.helper=",
    "http.lowSpeedLimit=1000",
    "http.lowSpeedTime=20",
    "advice.detachedHead=false",
)


class GitError(Exception):
    """A Git command failed; the message is its last line of output."""


def git(*args: str, cwd: Path | None = None) -> str:
    """Run one Git command outside of any repository of the caller.

    Returns:
        The standard output.

    Raises:
        GitError: If the command fails or runs for too long.
    """
    # A hook sets GIT_DIR and others, which would redirect this command.
    local = subprocess.run(
        ["git", "rev-parse", "--local-env-vars"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    env = {key: value for key, value in os.environ.items() if key not in local}
    env |= {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true"}
    options = [part for setting in SETTINGS for part in ("-c", setting)]
    try:
        return subprocess.run(
            ["git", *options, *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
            timeout=TIMEOUT,
        ).stdout
    except subprocess.CalledProcessError as error:
        lines = error.stderr.strip().splitlines() or [
            f"exit {error.returncode}"
        ]
        raise GitError(lines[-1]) from error
    except subprocess.TimeoutExpired as error:
        message = f"no result after {TIMEOUT} seconds"
        raise GitError(message) from error
