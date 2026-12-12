# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

"""Helpers for managing Nix profile entries."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

DEFAULT_ATTR = "default"
ATTR_PATH_PREFIX_RE = re.compile(
    r"^(?:legacyPackages|packages)\.[^.]+\.",
)


@dataclass(frozen=True)
class ProfileEntry:
    """A normalized active entry from `nix profile list --json`."""

    profile_name: str
    original_url: str
    attr_path: str
    normalized_attr: str

    @classmethod
    def from_profile_element(
        cls,
        profile_name: str,
        element: dict[str, object],
    ) -> ProfileEntry:
        """Build an entry from raw Nix profile JSON.

        Returns:
            A normalized active profile entry.

        Raises:
            TypeError: If profile JSON has an unexpected field type.
            ValueError: If required strings are empty.
        """

        original_url = element.get("originalUrl")
        attr_path = element.get("attrPath")
        if not isinstance(original_url, str):
            msg = (
                f"nix profile element '{profile_name}' is missing originalUrl"
            )
            raise TypeError(msg)
        if len(original_url) == 0:
            msg = (
                f"nix profile element '{profile_name}' is missing originalUrl"
            )
            raise ValueError(msg)
        if not isinstance(attr_path, str):
            msg = f"nix profile element '{profile_name}' is missing attrPath"
            raise TypeError(msg)
        if len(attr_path) == 0:
            msg = f"nix profile element '{profile_name}' is missing attrPath"
            raise ValueError(msg)

        return cls(
            profile_name=profile_name,
            original_url=original_url,
            attr_path=attr_path,
            normalized_attr=normalize_attr_path(attr_path),
        )

    def to_result_dict(self) -> dict[str, str]:
        """Return the stable module result shape for a profile entry.

        Returns:
            A stable subset of profile entry fields.
        """

        return {
            "profile_name": self.profile_name,
            "original_url": self.original_url,
            "attr_path": self.attr_path,
            "normalized_attr": self.normalized_attr,
        }


def normalize_flake_ref(flake_ref: str) -> str:
    """Normalize a user-facing flake ref to the `originalUrl` form.

    Returns:
        The flake ref as Nix stores it in profile metadata.
    """

    if ":" in flake_ref:
        return flake_ref
    if flake_ref.startswith("/"):
        return flake_ref
    if flake_ref.startswith("./"):
        return flake_ref
    if flake_ref.startswith("../"):
        return flake_ref
    return f"flake:{flake_ref}"


def normalize_attr_path(attr_path: str) -> str:
    """Strip system-specific Nix package prefixes from an attr path.

    Returns:
        The attribute path without a leading system-specific package prefix.
    """

    return ATTR_PATH_PREFIX_RE.sub("", attr_path, count=1)


def desired_attr(attr: str | None) -> str:
    """Return the normalized desired attribute for matching.

    Returns:
        The requested attribute, or the default package attribute.
    """

    return DEFAULT_ATTR if attr is None else attr


def render_installable(flake_ref: str, attr: str | None = None) -> str:
    """Render a flake installable for `nix profile add`.

    Returns:
        The installable string passed to Nix.
    """

    if attr is None:
        return flake_ref
    return f"{flake_ref}#{attr}"


def parse_profile_entries(stdout: str) -> list[ProfileEntry]:
    """Parse `nix profile list --json` output into normalized entries.

    Returns:
        Active profile entries in this collection's normalized shape.

    Raises:
        TypeError: If profile JSON has an unexpected container type.
    """

    payload = json.loads(stdout)
    elements = payload.get("elements") or {}
    if not isinstance(elements, dict):
        msg = "nix profile list JSON missing 'elements' mapping"
        raise TypeError(msg)

    entries = []
    for profile_name, element in elements.items():
        if not isinstance(profile_name, str):
            msg = "nix profile list JSON contains a non-string name"
            raise TypeError(msg)
        if not isinstance(element, dict):
            msg = f"nix profile element '{profile_name}' is not an object"
            raise TypeError(msg)
        if not element.get("active", True):
            continue

        entries.append(
            ProfileEntry.from_profile_element(profile_name, element)
        )

    return entries


def find_exact_matches(
    entries: list[ProfileEntry],
    flake_ref: str,
    attr: str | None,
) -> list[ProfileEntry]:
    """Find exact matches for the desired flake ref and attribute.

    Returns:
        Installed entries that match both the normalized flake ref and attr.
    """

    normalized_flake_ref = normalize_flake_ref(flake_ref)
    normalized_attr = desired_attr(attr)
    return [
        entry
        for entry in entries
        if entry.original_url == normalized_flake_ref
        and entry.normalized_attr == normalized_attr
    ]


def find_conflicts(
    entries: list[ProfileEntry],
    flake_ref: str,
    attr: str | None,
) -> list[ProfileEntry]:
    """Find installed entries that conflict with a non-default package.

    Returns:
        Installed entries with the same non-default attr from another flake.
    """

    if attr is None:
        return []

    normalized_flake_ref = normalize_flake_ref(flake_ref)
    return [
        entry
        for entry in entries
        if entry.normalized_attr == attr
        and entry.original_url != normalized_flake_ref
    ]
