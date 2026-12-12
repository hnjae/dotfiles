#!/usr/bin/python
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

"""Manage user-level Nix profile packages."""

from __future__ import annotations

DOCUMENTATION = r"""
---
module: profile_package
short_description: Manage user-level nix profile packages
description:
  - Manage user-level C(nix profile) entries.
  - Supports both regular package attributes and flake default packages.
  - Replaces installed non-default package entries from other flake refs
    when they share the same attribute as the desired package.
options:
  packages:
    description:
      - Nix profile package entries to manage.
      - Each entry can set C(flake_ref) and C(attr).
      - With C(state=present), entry C(flake_ref) defaults to C(nixpkgs).
      - With C(state=present), omit entry C(attr) to target the flake's default package.
      - With C(state=absent), C(attr) is required and is interpreted as the
        Nix profile element name to remove.
      - With C(state=absent), entry C(flake_ref) is not supported because
        C(nix profile remove) removes by profile element name, not flake ref.
    type: list
    elements: dict
    required: true
    suboptions:
      flake_ref:
        description:
          - Flake reference used to resolve the package with C(state=present).
          - Unsupported with C(state=absent).
        type: str
      attr:
        description:
          - With C(state=present), logical package attribute path within the flake.
          - With C(state=absent), Nix profile element name to remove.
        type: str
      state:
        description:
          - Unsupported. Set O(state) once at the module level instead.
          - If this appears in a package entry, the module fails.
        type: str
  state:
    description:
      - Desired state for all package entries.
    type: str
    choices:
      - present
      - absent
    default: present
author:
  - hnjae (@hnjae)
requirements:
  - nix
attributes:
  check_mode:
    description:
      - Supports check mode and predicts profile changes without modifying the profile.
    support: full
"""

EXAMPLES = r"""
- name: Install obsidian from nixpkgs
  hnjae.nix.profile_package:
    packages:
      - attr: obsidian
    state: present

- name: Install a default package from a Git flake
  hnjae.nix.profile_package:
    packages:
      - flake_ref: git+ssh://hnjae@eris/srv/git/na-utils.git
    state: present

- name: Install multiple packages from one flake
  hnjae.nix.profile_package:
    packages:
      - flake_ref: github:hnjae/nix-packages
        attr: brave
      - flake_ref: github:hnjae/nix-packages
        attr: obsidian
    state: present

- name: Remove packages
  hnjae.nix.profile_package:
    packages:
      - attr: obsidian
      - attr: brave
    state: absent
"""

RETURN = r"""
command:
  description: Exact command or command sequence executed or predicted in check mode.
  returned: always
  type: str
commands:
  description: Exact commands executed or predicted in order.
  returned: always
  type: list
  elements: str
installable:
  description:
    - Nix installable rendered from C(flake_ref) and C(attr) with C(state=present).
    - Profile element name with C(state=absent).
  returned: Per package result.
  type: str
package_results:
  description: Result summaries for each de-duplicated requested package.
  returned: always
  type: list
  elements: dict
conflicts:
  description: Conflicting installed entries removed or planned for removal.
  returned: Per package result, when relevant.
  type: list
  elements: dict
  contains:
    profile_name:
      description: Profile element name used by C(nix profile remove).
      type: str
    original_url:
      description: Installed original flake URL.
      type: str
    attr_path:
      description: Installed raw flake attribute path.
      type: str
    normalized_attr:
      description: Installed normalized attribute used for matching.
      type: str
matched:
  description: Matched installed profile entry, when one exists.
  returned: Per package result, when relevant.
  type: dict
  contains:
    profile_name:
      description: Profile element name used by C(nix profile remove).
      type: str
    original_url:
      description: Installed original flake URL.
      type: str
    attr_path:
      description: Installed raw flake attribute path.
      type: str
    normalized_attr:
      description: Installed normalized attribute used for matching.
      type: str
"""


from dataclasses import dataclass, field
from shlex import join as shlex_join
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from typing import Any

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.hnjae.nix.plugins.module_utils.nix_profile import (
    ProfileEntry,
    find_conflicts,
    find_exact_matches,
    normalize_flake_ref,
    parse_profile_entries,
    render_installable,
)


@dataclass(frozen=True)
class PackageRequest:
    """A validated package request from module parameters."""

    flake_ref: str | None
    normalized_flake_ref: str | None
    attr: str | None
    state: str
    installable: str

    @property
    def is_present(self) -> bool:
        return self.state == "present"

    @property
    def absent_profile_name(self) -> str:
        if self.attr is None:
            msg = "absent package request is missing attr"
            raise ValueError(msg)
        return self.attr

    @property
    def present_flake_ref(self) -> str:
        if self.flake_ref is None:
            msg = "present package request is missing flake_ref"
            raise ValueError(msg)
        return self.flake_ref

    @property
    def present_normalized_flake_ref(self) -> str:
        if self.normalized_flake_ref is None:
            msg = "present package request is missing normalized_flake_ref"
            raise ValueError(msg)
        return self.normalized_flake_ref

    def target_key(self) -> tuple[str, str]:
        if not self.is_present:
            return ("__profile_name__", self.absent_profile_name)
        return (
            self.present_normalized_flake_ref,
            self.attr if self.attr is not None else "__default__",
        )


@dataclass(frozen=True)
class PackageResult:
    """A per-package plan result before Ansible result serialization."""

    changed: bool
    installable: str
    commands: list[str]
    matched: ProfileEntry | None = None
    conflicts: list[ProfileEntry] = field(default_factory=list)

    def to_module_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "changed": self.changed,
            "installable": self.installable,
            "command": _join_command_strings(self.commands),
            "commands": self.commands,
        }
        if self.matched is not None:
            result["matched"] = self.matched.to_result_dict()
        if len(self.conflicts) > 0:
            result["conflicts"] = [
                conflict.to_result_dict() for conflict in self.conflicts
            ]
        return result


@dataclass(frozen=True)
class BatchPlan:
    """A complete batch plan for the requested profile changes."""

    commands: list[list[str]]
    package_results: list[PackageResult]

    @property
    def rendered_commands(self) -> list[str]:
        return _render_commands(self.commands)

    @property
    def package_result_dicts(self) -> list[dict[str, object]]:
        return [
            package_result.to_module_dict()
            for package_result in self.package_results
        ]

    def to_module_result(self) -> dict[str, object]:
        commands = self.rendered_commands
        return {
            "changed": any(
                package_result.changed
                for package_result in self.package_results
            ),
            "command": _join_command_strings(commands),
            "commands": commands,
            "package_results": self.package_result_dicts,
        }


@dataclass(frozen=True)
class PresentPlanItem:
    """Intermediate state for present package planning."""

    request: PackageRequest
    matched: ProfileEntry | None
    conflicts: list[ProfileEntry]
    needs_add: bool


@dataclass(frozen=True)
class AbsentPlanItem:
    """Intermediate state for absent package planning."""

    request: PackageRequest
    matched: ProfileEntry | None


def _clean_non_empty(
    module: AnsibleModule, value: str | None, field: str
) -> str:
    if value is None:
        module.fail_json(msg=f"{field} is required")

    cleaned = value.strip()
    if len(cleaned) == 0:
        module.fail_json(msg=f"{field} must be a non-empty string")
    return cleaned


def _list_entries(module: AnsibleModule) -> list[ProfileEntry]:
    list_command = ["nix", "profile", "list", "--json", "--no-pretty"]
    rc, stdout, stderr = module.run_command(
        list_command,
        environ_update={"NIXPKGS_ALLOW_UNFREE": "1"},
    )
    if rc != 0:
        module.fail_json(
            msg="failed to list installed nix profile packages",
            command=shlex_join(list_command),
            rc=rc,
            stdout=stdout,
            stderr=stderr,
        )

    try:
        return parse_profile_entries(stdout)
    except (TypeError, ValueError) as exc:
        module.fail_json(
            msg=f"failed to parse nix profile list output: {exc}",
            command=shlex_join(list_command),
            stdout=stdout,
            stderr=stderr,
        )


def _render_commands(commands: list[list[str]]) -> list[str]:
    return [shlex_join(command) for command in commands]


def _join_command_strings(commands: list[str]) -> str:
    return " && ".join(commands)


def _deduped_strings(values: list[str]) -> list[str]:
    deduped = []
    seen = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return deduped


def _validated_package_request(
    module: AnsibleModule,
    package: dict[str, Any],
    index: int,
) -> PackageRequest:
    state = cast("str", module.params["state"])
    if package.get("state") is not None:
        module.fail_json(
            msg=(
                "packages entries must not set state; set state once at the "
                f"module level: packages[{index}]"
            ),
        )

    attr = package.get("attr")
    if attr is not None:
        attr = _clean_non_empty(module, attr, f"packages[{index}].attr")
        if "#" in attr:
            module.fail_json(
                msg=f"packages[{index}].attr must not contain '#' characters",
            )

    if state == "absent":
        if package.get("flake_ref") is not None:
            module.fail_json(
                msg=(
                    f"packages[{index}].flake_ref is not supported when "
                    "state=absent; remove by profile element name in attr"
                ),
            )
        attr = _clean_non_empty(module, attr, f"packages[{index}].attr")
        return PackageRequest(
            flake_ref=None,
            normalized_flake_ref=None,
            attr=attr,
            state=state,
            installable=attr,
        )

    flake_ref_value = package.get("flake_ref")
    if flake_ref_value is None:
        flake_ref_value = "nixpkgs"

    flake_ref = _clean_non_empty(
        module,
        flake_ref_value,
        f"packages[{index}].flake_ref",
    )

    return PackageRequest(
        flake_ref=flake_ref,
        normalized_flake_ref=normalize_flake_ref(flake_ref),
        attr=attr,
        state=state,
        installable=render_installable(flake_ref, attr),
    )


def _validated_requests(module: AnsibleModule) -> list[PackageRequest]:
    packages = module.params["packages"]
    if len(packages) == 0:
        module.fail_json(msg="packages must contain at least one entry")

    requests = [
        _validated_package_request(module, package, index)
        for index, package in enumerate(packages)
    ]
    deduped: list[PackageRequest] = []
    seen_targets: set[tuple[str, str]] = set()
    nondefault_attrs: dict[str, str] = {}

    for request in requests:
        target = request.target_key()
        if target in seen_targets:
            continue
        seen_targets.add(target)

        if request.is_present and request.attr is not None:
            existing_flake_ref = nondefault_attrs.get(request.attr)
            normalized_flake_ref = request.present_normalized_flake_ref
            if (
                existing_flake_ref is not None
                and existing_flake_ref != normalized_flake_ref
            ):
                module.fail_json(
                    msg=(
                        "packages contains conflicting entries for attr "
                        f"{request.attr!r} from multiple flake refs"
                    ),
                    attr=request.attr,
                    flake_refs=[
                        existing_flake_ref,
                        normalized_flake_ref,
                    ],
                )
            nondefault_attrs[request.attr] = normalized_flake_ref

        deduped.append(request)

    return deduped


def _find_present_match(
    module: AnsibleModule,
    entries: list[ProfileEntry],
    request: PackageRequest,
) -> ProfileEntry | None:
    exact_matches = find_exact_matches(
        entries,
        request.present_flake_ref,
        request.attr,
    )

    if len(exact_matches) > 1:
        module.fail_json(
            msg=(
                "found multiple installed nix profile entries matching "
                f"{request.installable}; refusing to continue"
            ),
            installable=request.installable,
            matched=[entry.to_result_dict() for entry in exact_matches],
        )

    if len(exact_matches) == 0:
        return None
    return exact_matches[0]


def _find_absent_match(
    entries: list[ProfileEntry],
    request: PackageRequest,
) -> ProfileEntry | None:
    profile_name = request.absent_profile_name
    matches = [
        entry for entry in entries if entry.profile_name == profile_name
    ]
    if len(matches) == 0:
        return None
    return matches[0]


def _present_commands(
    conflict_names: list[str],
    add_installables: list[str],
) -> list[list[str]]:
    commands: list[list[str]] = []
    remove_names = _deduped_strings(conflict_names)
    if len(remove_names) > 0:
        remove_command = ["nix", "profile", "remove", *remove_names]
        commands.append(remove_command)
    add_installables = _deduped_strings(add_installables)
    if len(add_installables) > 0:
        add_command = [
            "nix",
            "profile",
            "add",
            "--impure",
            *add_installables,
        ]
        commands.append(add_command)

    return commands


def _present_package_result(
    pending_result: PresentPlanItem,
    remove_command_string: str,
    add_command_string: str,
) -> PackageResult:
    package_commands = []
    if len(pending_result.conflicts) > 0:
        package_commands.append(remove_command_string)
    if pending_result.needs_add:
        package_commands.append(add_command_string)

    return PackageResult(
        changed=len(package_commands) > 0,
        installable=pending_result.request.installable,
        commands=package_commands,
        matched=pending_result.matched,
        conflicts=pending_result.conflicts,
    )


def _build_present_plan(
    module: AnsibleModule,
    entries: list[ProfileEntry],
    requests: list[PackageRequest],
) -> BatchPlan:
    pending_results: list[PresentPlanItem] = []
    conflict_names = []
    add_installables = []

    for request in requests:
        matched = _find_present_match(module, entries, request)
        conflicts = find_conflicts(
            entries,
            request.present_flake_ref,
            request.attr,
        )
        needs_add = matched is None
        if needs_add:
            add_installables.append(request.installable)
        conflict_names.extend(entry.profile_name for entry in conflicts)
        pending_results.append(
            PresentPlanItem(
                request=request,
                matched=matched,
                conflicts=conflicts,
                needs_add=needs_add,
            ),
        )

    commands = _present_commands(
        conflict_names,
        add_installables,
    )
    remove_command = next(
        (command for command in commands if command[2] == "remove"),
        [],
    )
    add_command = next(
        (command for command in commands if command[2] == "add"),
        [],
    )
    remove_command_string = (
        shlex_join(remove_command) if remove_command else ""
    )
    add_command_string = shlex_join(add_command) if add_command else ""
    package_results = [
        _present_package_result(
            pending_result,
            remove_command_string,
            add_command_string,
        )
        for pending_result in pending_results
    ]

    return BatchPlan(commands=commands, package_results=package_results)


def _build_absent_plan(
    entries: list[ProfileEntry],
    requests: list[PackageRequest],
) -> BatchPlan:
    pending_results: list[AbsentPlanItem] = []
    remove_names = []
    for request in requests:
        matched = _find_absent_match(entries, request)
        if matched is not None:
            remove_names.append(matched.profile_name)
        pending_results.append(
            AbsentPlanItem(request=request, matched=matched),
        )

    commands: list[list[str]] = []
    remove_command = []
    remove_names = _deduped_strings(remove_names)
    if len(remove_names) > 0:
        remove_command = ["nix", "profile", "remove", *remove_names]
        commands.append(remove_command)

    remove_command_string = (
        shlex_join(remove_command) if remove_command else ""
    )
    package_results = []
    for pending_result in pending_results:
        package_commands = (
            [remove_command_string]
            if pending_result.matched is not None
            else []
        )
        package_results.append(
            PackageResult(
                changed=pending_result.matched is not None,
                installable=pending_result.request.installable,
                commands=package_commands,
                matched=pending_result.matched,
            ),
        )

    return BatchPlan(commands=commands, package_results=package_results)


def _execute_plan(
    module: AnsibleModule,
    plan: BatchPlan,
) -> dict[str, object]:
    if module.check_mode or len(plan.commands) == 0:
        return plan.to_module_result()

    stdout_chunks = []
    stderr_chunks = []
    completed_commands = []
    for command in plan.commands:
        command_string = shlex_join(command)
        rc, stdout, stderr = module.run_command(
            command,
            environ_update={"NIXPKGS_ALLOW_UNFREE": "1"},
        )
        if rc != 0:
            failure_kwargs: dict[str, object] = {
                "command": command_string,
                "commands": plan.rendered_commands,
                "package_results": plan.package_result_dicts,
                "rc": rc,
                "stdout": stdout,
                "stderr": stderr,
            }
            if len(completed_commands) > 0:
                failure_kwargs["completed_commands"] = completed_commands
            module.fail_json(
                msg="failed to execute nix profile package batch command",
                **cast("dict[str, Any]", failure_kwargs),
            )

        completed_commands.append(command_string)
        if len(stdout) > 0:
            stdout_chunks.append(stdout)
        if len(stderr) > 0:
            stderr_chunks.append(stderr)

    result = plan.to_module_result()
    if len(stdout_chunks) > 0:
        result["stdout"] = "\n".join(stdout_chunks)
    if len(stderr_chunks) > 0:
        result["stderr"] = "\n".join(stderr_chunks)
    return result


def main() -> None:
    module = AnsibleModule(
        argument_spec={
            "packages": {
                "type": "list",
                "elements": "dict",
                "required": True,
                "options": {
                    "flake_ref": {"type": "str"},
                    "attr": {"type": "str"},
                    "state": {"type": "str"},
                },
            },
            "state": {
                "type": "str",
                "choices": ["present", "absent"],
                "default": "present",
            },
        },
        supports_check_mode=True,
    )

    requests = _validated_requests(module)
    entries = _list_entries(module)
    if requests[0].is_present:
        plan = _build_present_plan(module, entries, requests)
    else:
        plan = _build_absent_plan(entries, requests)

    module.exit_json(**_execute_plan(module, plan))


if __name__ == "__main__":
    main()
