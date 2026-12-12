# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

"""Unit tests for the profile_package module."""

from __future__ import annotations

import json
from shlex import join as shlex_join
from typing import TYPE_CHECKING, TypedDict, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from typing import Any

import pytest

from ansible_collections.hnjae.nix.plugins.modules import profile_package


class ModuleExitError(Exception):
    """Raised when the fake Ansible module exits successfully."""


class ModuleFailError(Exception):
    """Raised when the fake Ansible module fails."""


class RunState(TypedDict):
    commands: list[list[str]]
    environments: list[dict[str, str] | None]
    responses: Iterator[tuple[int, str, str]]


def _run_module(
    monkeypatch: pytest.MonkeyPatch,
    *,
    params: dict[str, Any],
    responses: Iterable[tuple[int, str, str]],
    check_mode: bool = False,
) -> tuple[dict[str, object], RunState]:
    state: RunState = {
        "commands": [],
        "environments": [],
        "responses": iter(responses),
    }

    class FakeAnsibleModule:
        def __init__(
            self,
            *,
            argument_spec: dict[str, object],
            supports_check_mode: bool,
        ) -> None:
            del argument_spec, supports_check_mode
            self.params = params
            self.check_mode = check_mode

        def run_command(
            self,
            command: list[str],
            environ_update: dict[str, str] | None = None,
        ) -> tuple[int, str, str]:
            state["commands"].append(command)
            state["environments"].append(environ_update)
            return next(state["responses"])

        def exit_json(self, **kwargs: object) -> None:
            raise ModuleExitError(kwargs)

        def fail_json(self, **kwargs: object) -> None:
            raise ModuleFailError(kwargs)

    monkeypatch.setattr(profile_package, "AnsibleModule", FakeAnsibleModule)

    with pytest.raises(ModuleExitError) as exc_info:
        profile_package.main()

    return exc_info.value.args[0], state


def _run_module_fail(
    monkeypatch: pytest.MonkeyPatch,
    *,
    params: dict[str, Any],
    responses: Iterable[tuple[int, str, str]] = (),
) -> dict[str, object]:
    class FakeAnsibleModule:
        def __init__(
            self,
            *,
            argument_spec: dict[str, object],
            supports_check_mode: bool,
        ) -> None:
            del argument_spec, supports_check_mode
            self.params = params
            self.check_mode = False

        def run_command(
            self,
            command: list[str],
            environ_update: dict[str, str] | None = None,
        ) -> tuple[int, str, str]:
            del command, environ_update
            return next(iter(responses))

        def exit_json(self, **kwargs: object) -> None:
            raise ModuleExitError(kwargs)

        def fail_json(self, **kwargs: object) -> None:
            raise ModuleFailError(kwargs)

    monkeypatch.setattr(profile_package, "AnsibleModule", FakeAnsibleModule)

    with pytest.raises(ModuleFailError) as exc_info:
        profile_package.main()

    return exc_info.value.args[0]


def _run_module_command_fail(
    monkeypatch: pytest.MonkeyPatch,
    *,
    params: dict[str, Any],
    responses: Iterable[tuple[int, str, str]],
) -> tuple[dict[str, object], RunState]:
    state: RunState = {
        "commands": [],
        "environments": [],
        "responses": iter(responses),
    }

    class FakeAnsibleModule:
        def __init__(
            self,
            *,
            argument_spec: dict[str, object],
            supports_check_mode: bool,
        ) -> None:
            del argument_spec, supports_check_mode
            self.params = params
            self.check_mode = False

        def run_command(
            self,
            command: list[str],
            environ_update: dict[str, str] | None = None,
        ) -> tuple[int, str, str]:
            state["commands"].append(command)
            state["environments"].append(environ_update)
            return next(state["responses"])

        def exit_json(self, **kwargs: object) -> None:
            raise ModuleExitError(kwargs)

        def fail_json(self, **kwargs: object) -> None:
            raise ModuleFailError(kwargs)

    monkeypatch.setattr(profile_package, "AnsibleModule", FakeAnsibleModule)

    with pytest.raises(ModuleFailError) as exc_info:
        profile_package.main()

    return exc_info.value.args[0], state


def test_present_replaces_conflicting_package_before_adding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_command = shlex_join(
        [
            "nix",
            "profile",
            "add",
            "--impure",
            "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0#nodejs-slim",
        ]
    )
    list_payload = json.dumps(
        {
            "elements": {
                "nodejs-slim": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.nodejs-slim",
                    "originalUrl": "flake:nixpkgs",
                },
            },
        },
    )

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {
                    "flake_ref": "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0",
                    "attr": "nodejs-slim",
                },
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
            (0, "", ""),
        ],
    )

    assert result["changed"] is True
    assert result["commands"] == [
        "nix profile remove nodejs-slim",
        install_command,
    ]
    assert result["command"] == (
        f"nix profile remove nodejs-slim && {install_command}"
    )
    assert result["package_results"] == [
        {
            "changed": True,
            "command": (
                f"nix profile remove nodejs-slim && {install_command}"
            ),
            "commands": [
                "nix profile remove nodejs-slim",
                install_command,
            ],
            "installable": "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0#nodejs-slim",
            "conflicts": [
                {
                    "profile_name": "nodejs-slim",
                    "original_url": "flake:nixpkgs",
                    "attr_path": "legacyPackages.x86_64-linux.nodejs-slim",
                    "normalized_attr": "nodejs-slim",
                },
            ],
        },
    ]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "remove", "nodejs-slim"],
        [
            "nix",
            "profile",
            "add",
            "--impure",
            "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0#nodejs-slim",
        ],
    ]


def test_present_removes_conflicts_without_readding_exact_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps(
        {
            "elements": {
                "nodejs-slim": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.nodejs-slim",
                    "originalUrl": "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0",
                },
                "nodejs-slim-old": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.nodejs-slim",
                    "originalUrl": "flake:nixpkgs",
                },
            },
        },
    )

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {
                    "flake_ref": "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0",
                    "attr": "nodejs-slim",
                },
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    package_results = cast(
        "list[dict[str, object]]", result["package_results"]
    )
    package_result = package_results[0]
    assert result["changed"] is True
    assert package_result["matched"] == {
        "profile_name": "nodejs-slim",
        "original_url": "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0",
        "attr_path": "legacyPackages.x86_64-linux.nodejs-slim",
        "normalized_attr": "nodejs-slim",
    }
    assert result["commands"] == [
        "nix profile remove nodejs-slim-old",
    ]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "remove", "nodejs-slim-old"],
    ]


def test_present_check_mode_reports_replace_sequence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_command = shlex_join(
        [
            "nix",
            "profile",
            "add",
            "--impure",
            "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0#nodejs-slim",
        ]
    )
    list_payload = json.dumps(
        {
            "elements": {
                "nodejs-slim": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.nodejs-slim",
                    "originalUrl": "flake:nixpkgs",
                },
            },
        },
    )

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {
                    "flake_ref": "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0",
                    "attr": "nodejs-slim",
                },
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
        ],
        check_mode=True,
    )

    assert result["changed"] is True
    assert result["commands"] == [
        "nix profile remove nodejs-slim",
        install_command,
    ]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
    ]


def test_present_stops_when_conflict_remove_batch_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps(
        {
            "elements": {
                "brave": {
                    "active": True,
                    "attrPath": "packages.x86_64-linux.brave",
                    "originalUrl": "github:old/packages",
                },
            },
        },
    )

    result, state = _run_module_command_fail(
        monkeypatch,
        params={
            "packages": [
                {
                    "flake_ref": "github:hnjae/nix-packages",
                    "attr": "brave",
                },
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (1, "", "remove failed"),
        ],
    )

    assert result["command"] == "nix profile remove brave"
    assert result["commands"] == [
        "nix profile remove brave",
        "nix profile add --impure 'github:hnjae/nix-packages#brave'",
    ]
    assert "completed_commands" not in result
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "remove", "brave"],
    ]


def test_present_reports_completed_remove_when_add_batch_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps(
        {
            "elements": {
                "brave": {
                    "active": True,
                    "attrPath": "packages.x86_64-linux.brave",
                    "originalUrl": "github:old/packages",
                },
            },
        },
    )

    result, state = _run_module_command_fail(
        monkeypatch,
        params={
            "packages": [
                {
                    "flake_ref": "github:hnjae/nix-packages",
                    "attr": "brave",
                },
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
            (1, "", "add failed"),
        ],
    )

    assert result["command"] == (
        "nix profile add --impure 'github:hnjae/nix-packages#brave'"
    )
    assert result["completed_commands"] == ["nix profile remove brave"]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "remove", "brave"],
        [
            "nix",
            "profile",
            "add",
            "--impure",
            "github:hnjae/nix-packages#brave",
        ],
    ]


def test_present_manages_multiple_packages_after_listing_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps({"elements": {}})

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {
                    "flake_ref": "github:hnjae/nix-packages",
                    "attr": "brave",
                },
                {
                    "flake_ref": "github:hnjae/nix-packages",
                    "attr": "obsidian",
                },
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    assert result["changed"] is True
    assert result["commands"] == [
        "nix profile add --impure 'github:hnjae/nix-packages#brave' 'github:hnjae/nix-packages#obsidian'",
    ]
    package_results = cast(
        "list[dict[str, object]]", result["package_results"]
    )
    assert len(package_results) == 2
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        [
            "nix",
            "profile",
            "add",
            "--impure",
            "github:hnjae/nix-packages#brave",
            "github:hnjae/nix-packages#obsidian",
        ],
    ]


def test_absent_removes_multiple_packages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps(
        {
            "elements": {
                "brave": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.brave",
                    "originalUrl": "github:hnjae/nix-packages",
                },
                "obsidian": {
                    "active": True,
                    "attrPath": "legacyPackages.x86_64-linux.obsidian",
                    "originalUrl": "github:hnjae/nix-packages",
                },
            },
        },
    )

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {
                    "attr": "brave",
                },
                {
                    "attr": "obsidian",
                },
            ],
            "state": "absent",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    assert result["changed"] is True
    assert result["commands"] == [
        "nix profile remove brave obsidian",
    ]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "remove", "brave", "obsidian"],
    ]


def test_absent_matches_profile_name_without_flake_ref(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps(
        {
            "elements": {
                "brave": {
                    "active": True,
                    "attrPath": "packages.x86_64-linux.brave",
                    "originalUrl": "github:hnjae/nix-packages",
                },
            },
        },
    )

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {"attr": "brave"},
            ],
            "state": "absent",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    assert result["commands"] == ["nix profile remove brave"]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "remove", "brave"],
    ]


def test_exact_duplicate_package_entries_are_deduplicated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps({"elements": {}})

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {"flake_ref": "nixpkgs", "attr": "brave"},
                {"flake_ref": "flake:nixpkgs", "attr": "brave"},
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    assert result["commands"] == [
        "nix profile add --impure 'nixpkgs#brave'",
    ]
    package_results = cast(
        "list[dict[str, object]]", result["package_results"]
    )
    assert len(package_results) == 1
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "add", "--impure", "nixpkgs#brave"],
    ]


def test_conflicting_desired_nondefault_attrs_fail_before_listing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _run_module_fail(
        monkeypatch,
        params={
            "packages": [
                {"flake_ref": "nixpkgs", "attr": "brave"},
                {"flake_ref": "github:hnjae/nix-packages", "attr": "brave"},
            ],
            "state": "present",
        },
    )

    assert result["msg"] == (
        "packages contains conflicting entries for attr 'brave' from multiple flake refs"
    )


def test_different_default_package_flakes_are_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps({"elements": {}})

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {"flake_ref": "git+ssh://example.invalid/one.git"},
                {"flake_ref": "git+ssh://example.invalid/two.git"},
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    assert result["commands"] == [
        "nix profile add --impure git+ssh://example.invalid/one.git git+ssh://example.invalid/two.git",
    ]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        [
            "nix",
            "profile",
            "add",
            "--impure",
            "git+ssh://example.invalid/one.git",
            "git+ssh://example.invalid/two.git",
        ],
    ]


def test_none_injected_package_suboptions_are_treated_as_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_payload = json.dumps({"elements": {}})

    result, state = _run_module(
        monkeypatch,
        params={
            "packages": [
                {"flake_ref": None, "attr": "brave", "state": None},
            ],
            "state": "present",
        },
        responses=[
            (0, list_payload, ""),
            (0, "", ""),
        ],
    )

    assert result["commands"] == [
        "nix profile add --impure 'nixpkgs#brave'",
    ]
    assert state["commands"] == [
        ["nix", "profile", "list", "--json", "--no-pretty"],
        ["nix", "profile", "add", "--impure", "nixpkgs#brave"],
    ]


def test_item_level_state_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _run_module_fail(
        monkeypatch,
        params={
            "packages": [
                {"flake_ref": "nixpkgs", "attr": "brave", "state": "absent"},
            ],
            "state": "present",
        },
    )

    assert result["msg"] == (
        "packages entries must not set state; set state once at the module "
        "level: packages[0]"
    )


def test_absent_rejects_flake_ref(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _run_module_fail(
        monkeypatch,
        params={
            "packages": [
                {"flake_ref": "nixpkgs", "attr": "brave"},
            ],
            "state": "absent",
        },
    )

    assert result["msg"] == (
        "packages[0].flake_ref is not supported when state=absent; remove by "
        "profile element name in attr"
    )


def test_absent_requires_attr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _run_module_fail(
        monkeypatch,
        params={
            "packages": [
                {},
            ],
            "state": "absent",
        },
    )

    assert result["msg"] == "packages[0].attr is required"


def test_empty_packages_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = _run_module_fail(
        monkeypatch,
        params={
            "packages": [],
            "state": "present",
        },
    )

    assert result["msg"] == "packages must contain at least one entry"
