# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Find the newest commit of an external and write it into its manifest."""

from __future__ import annotations

import re
import tomllib
from typing import TYPE_CHECKING

from .git import GitError, git

if TYPE_CHECKING:
    from .manifest import External

VERSION_TAG = re.compile(r"refs/tags/v?(\d+(?:\.\d+)*)")


def newest(external: External) -> tuple[str, str]:
    """Ask the remote for the commit that an external should pin.

    Returns:
        The commit, and the tag or branch that names it.

    Raises:
        GitError: If the remote has no such branch, or no version tag.
    """
    if external.branch:
        ref = f"refs/heads/{external.branch}"
        commit = _list_refs(external.url, ref).get(ref)
        if commit is None:
            message = f"no branch {external.branch}"
            raise GitError(message)
        return commit, external.branch
    refs = _list_refs(external.url, "refs/tags/*")
    versions = {
        tuple(map(int, match[1].split("."))): ref
        for ref in refs
        if (match := VERSION_TAG.fullmatch(ref))
    }
    if not versions:
        message = "no version tag; name a branch"
        raise GitError(message)
    ref = versions[max(versions)]
    # The peeled entry of an annotated tag names its commit.
    return refs.get(f"{ref}^{{}}", refs[ref]), ref.removeprefix("refs/tags/")


def _list_refs(url: str, pattern: str) -> dict[str, str]:
    """List the refs of a remote.

    Returns:
        The object hashes keyed by ref.
    """
    lines = git("ls-remote", url, pattern).splitlines()
    return {
        ref: commit for commit, ref in (line.split("\t") for line in lines)
    }


def pin(external: External, commit: str) -> None:
    """Write another commit into the manifest, leaving the rest as it is.

    Raises:
        ValueError: If the line of the commit cannot be found.
    """
    text = external.manifest.read_text(encoding="utf-8")
    wanted = tomllib.loads(text)
    wanted[external.name]["commit"] = commit
    # A replacement that hits another table would not parse to `wanted`.
    candidates = (
        text[: match.start()] + commit + text[match.end() :]
        for match in re.finditer(external.commit, text)
    )
    for candidate in candidates:
        if tomllib.loads(candidate) == wanted:
            external.manifest.write_text(candidate, encoding="utf-8")
            return
    message = f"{external.manifest}: cannot find the commit of {external.name}"
    raise ValueError(message)
