# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

"""Unit tests for Nix profile helper logic."""

from __future__ import annotations

import json

from ansible_collections.hnjae.nix.plugins.module_utils.nix_profile import (
    ProfileEntry,
    find_conflicts,
    find_exact_matches,
    normalize_attr_path,
    normalize_flake_ref,
    parse_profile_entries,
    render_installable,
)


def test_normalize_flake_ref_prefixes_registry_names() -> None:
    assert normalize_flake_ref("nixpkgs") == "flake:nixpkgs"
    assert normalize_flake_ref("nixpkgs-unstable") == "flake:nixpkgs-unstable"


def test_normalize_flake_ref_keeps_url_like_refs() -> None:
    assert (
        normalize_flake_ref("github:nixos/nixpkgs") == "github:nixos/nixpkgs"
    )
    assert (
        normalize_flake_ref("git+ssh://hnjae@eris/srv/git/na-utils.git")
        == "git+ssh://hnjae@eris/srv/git/na-utils.git"
    )


def test_normalize_attr_path_strips_nix_system_prefixes() -> None:
    assert normalize_attr_path("legacyPackages.x86_64-linux.brave") == "brave"
    assert normalize_attr_path("packages.x86_64-linux.default") == "default"
    assert (
        normalize_attr_path("python312Packages.pipenv")
        == "python312Packages.pipenv"
    )


def test_render_installable_supports_regular_and_default_packages() -> None:
    assert render_installable("nixpkgs", "obsidian") == "nixpkgs#obsidian"
    assert (
        render_installable("git+ssh://hnjae@eris/srv/git/na-utils.git")
        == "git+ssh://hnjae@eris/srv/git/na-utils.git"
    )


def test_parse_profile_entries_keeps_default_package_remove_key() -> None:
    payload = json.dumps(
        {
            "elements": {
                "brave": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.brave",
                    "originalUrl": "flake:nixpkgs",
                },
                "git+ssh://hnjae@eris/srv/git/na-utils.git#packages.x86_64-linux.default": {
                    "active": True,
                    "attrPath": "packages.x86_64-linux.default",
                    "originalUrl": "git+ssh://hnjae@eris/srv/git/na-utils.git",
                },
            },
        },
    )

    entries = parse_profile_entries(payload)

    assert entries == [
        ProfileEntry(
            profile_name="brave",
            original_url="flake:nixpkgs",
            attr_path="legacyPackages.x86_64-linux.brave",
            normalized_attr="brave",
        ),
        ProfileEntry(
            profile_name="git+ssh://hnjae@eris/srv/git/na-utils.git#packages.x86_64-linux.default",
            original_url="git+ssh://hnjae@eris/srv/git/na-utils.git",
            attr_path="packages.x86_64-linux.default",
            normalized_attr="default",
        ),
    ]
    assert entries[0].to_result_dict() == {
        "profile_name": "brave",
        "original_url": "flake:nixpkgs",
        "attr_path": "legacyPackages.x86_64-linux.brave",
        "normalized_attr": "brave",
    }


def test_find_exact_match_supports_default_package_entries() -> None:
    entries = [
        ProfileEntry(
            profile_name="git+ssh://hnjae@eris/srv/git/na-utils.git#packages.x86_64-linux.default",
            original_url="git+ssh://hnjae@eris/srv/git/na-utils.git",
            attr_path="packages.x86_64-linux.default",
            normalized_attr="default",
        ),
    ]

    assert (
        find_exact_matches(
            entries,
            "git+ssh://hnjae@eris/srv/git/na-utils.git",
            None,
        )
        == entries
    )


def test_find_conflicts_only_applies_to_non_default_packages() -> None:
    entries = [
        ProfileEntry(
            profile_name="brave",
            original_url="flake:nixpkgs-unstable",
            attr_path="legacyPackages.x86_64-linux.brave",
            normalized_attr="brave",
        ),
        ProfileEntry(
            profile_name="git+ssh://hnjae@eris/srv/git/na-utils.git#packages.x86_64-linux.default",
            original_url="git+ssh://hnjae@eris/srv/git/na-utils.git",
            attr_path="packages.x86_64-linux.default",
            normalized_attr="default",
        ),
    ]

    assert find_conflicts(entries, "nixpkgs", "brave") == [entries[0]]
    assert (
        find_conflicts(
            entries,
            "git+ssh://hnjae@eris/srv/git/na-utils.git",
            None,
        )
        == []
    )
