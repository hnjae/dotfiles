#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Regenerate BASE_INSTRUCTIONS.md from the installed codex release.

The upstream system prompt comes from openai/codex at the tag matching the
installed binary. `rewrite` replaces upstream's ban on unrequested commits with
the `git-commit` skill instruction, and `rumdl fmt` makes the result match the
repository's Markdown rules. Edit `rewrite`, not the output. A codex upgrade
can leave the prompt unchanged, so `--check` compares content instead of a
version string.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import NoReturn

PROMPT_URL = (
    "https://raw.githubusercontent.com/openai/codex/"
    "rust-v{version}/codex-rs/models-manager/prompt.md"
)
PROMPT_FILE = (
    Path(__file__).resolve().parents[1]
    / "link/home/.codex/BASE_INSTRUCTIONS.md"
)


def fail(message: str) -> NoReturn:
    """Print an error message and exit with status 1."""
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def codex_version() -> str:
    """Return the installed codex version.

    Returns:
        The dotted version parsed from `codex --version`.
    """
    try:
        out = subprocess.run(
            ["codex", "--version"], capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        fail("codex is not on PATH; cannot pin the prompt version")
    match = re.search(r"\d+\.\d+\.\d+", out)
    if not match:
        fail(
            f"cannot parse a version from `codex --version` output: {out.strip()!r}"
        )
    return match.group(0)


def fetch_prompt(version: str) -> str:
    """Fetch the upstream prompt for a codex release.

    Returns:
        The prompt text.
    """
    url = PROMPT_URL.format(version=version)
    # Audited open call: the url is built from this module's https constant.
    request = urllib.request.Request(url)  # ruff: ignore[suspicious-url-open-usage]
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage]
            return response.read().decode()
    except urllib.error.HTTPError as err:
        fail(
            f"fetching {url} failed with HTTP {err.code}; the release tag may not exist yet"
        )


GIT_COMMIT_BULLET_RE = re.compile(
    r"^- Do not `git commit` your changes or create new git branches "
    r"unless explicitly requested\.$",
    re.MULTILINE,
)
# AGENTS.md decides when to commit, and upstream's ban would contradict it.
GIT_COMMIT_BULLET = "- When you commit, use the `git-commit` skill."


def rewrite(prompt: str) -> str:
    """Replace the upstream commit ban with the repository's commit guidance.

    Returns:
        The rewritten prompt.
    """
    prompt, count = GIT_COMMIT_BULLET_RE.subn(
        GIT_COMMIT_BULLET, prompt, count=1
    )
    if count != 1:
        fail(
            "could not find the git commit instruction in the upstream prompt"
        )
    return prompt


def format_markdown(body: str) -> str:
    """Format generated Markdown with the repository's rumdl configuration.

    Returns:
        The formatted Markdown.
    """
    try:
        result = subprocess.run(
            ["rumdl", "fmt", "-"],
            input=body,
            text=True,
            capture_output=True,
            check=True,
        )
    except FileNotFoundError:
        fail("rumdl is not on PATH; cannot format the prompt file")
    except subprocess.CalledProcessError as err:
        fail(f"rumdl fmt failed: {err.stderr.strip()}")
    return result.stdout


def render(version: str) -> str:
    """Render the prompt for a codex release.

    Returns:
        The rewritten and formatted prompt.
    """
    return format_markdown(rewrite(fetch_prompt(version)))


def current() -> str | None:
    """Return the checked-in prompt.

    Returns:
        The file content, or None when the file does not exist.
    """
    if not PROMPT_FILE.is_file():
        return None
    return PROMPT_FILE.read_text(encoding="utf-8")


def check() -> None:
    """Exit non-zero when the prompt file is stale for the installed codex."""
    version = codex_version()
    if current() != render(version):
        fail(
            f"{PROMPT_FILE} is stale for codex {version}; "
            "run `just instructions-update`"
        )
    print(f"instructions match codex {version}")


def update() -> None:
    """Write the prompt file when its content changed."""
    body = render(codex_version())
    if current() == body:
        print(f"{PROMPT_FILE} is up to date")
        return
    PROMPT_FILE.write_text(body, encoding="utf-8")
    print(f"wrote {PROMPT_FILE}")
    print("restart codex to apply: pkill -f 'codex app-server'")


def main() -> None:
    """Run the command-line interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="only verify that the prompt file matches the installed codex",
    )
    args = parser.parse_args()
    if args.check:
        check()
        return
    update()


if __name__ == "__main__":
    main()
