# `hnjae.nix.profile_package` Spec

## Summary

`hnjae.nix.profile_package` manages user-level `nix profile` entries from a
list of desired packages. It supports regular package attributes and flake
default packages, and provides idempotent `present` and `absent` semantics.

The module follows the common Ansible package-module pattern where one module
accepts multiple package entries and applies one top-level `state` to all of
them.

## Public Interface

### `packages`

- Type: `list`
- Elements: `dict`
- Required: yes

Each package entry supports:

- `flake_ref`
    - Type: `str`
    - Required with `state=present`: no
    - Default with `state=present`: `nixpkgs`
    - Supported with `state=absent`: no
- `attr`
    - Type: `str`
    - Required with `state=present`: no
    - Required with `state=absent`: yes
    - With `state=present`, omit to target the flake's default package.
    - With `state=absent`, interpreted as the Nix profile element name.

Package entries must not contain `state`. Desired state is module-level.

### `state`

- Type: `str`
- Required: no
- Default: `present`
- Choices: `present`, `absent`

The desired state applied to every package entry.

## Examples

Install packages:

```yaml
- name: Install Nix profile packages
  hnjae.nix.profile_package:
    packages:
      - flake_ref: github:hnjae/nix-packages
        attr: brave
      - flake_ref: github:hnjae/nix-packages
        attr: obsidian
      - attr: zathura
    state: present
```

Install default packages from Git flakes:

```yaml
- name: Install default packages
  hnjae.nix.profile_package:
    packages:
      - flake_ref: git+ssh://hnjae@eris/srv/git/utils.git
      - flake_ref: git+ssh://hnjae@eris/srv/git/na-utils.git
    state: present
```

Remove packages:

```yaml
- name: Remove packages
  hnjae.nix.profile_package:
    packages:
      - attr: brave
      - attr: obsidian
    state: absent
```

## Installable Rendering

The module renders each installable passed to Nix as follows:

- If `attr` is set: `<flake_ref>#<attr>`
- If `attr` is omitted: `<flake_ref>`

Examples:

- `flake_ref: nixpkgs`, `attr: obsidian` -> `nixpkgs#obsidian`
- `flake_ref: git+ssh://host/repo.git`, no `attr` -> `git+ssh://host/repo.git`

## Validation And De-Duplication

The module fails early when:

- `packages` is empty
- with `state=present`, a package entry `flake_ref` is not a non-empty string
- with `state=absent`, a package entry contains `flake_ref`
- a package entry `attr` is present but is not a non-empty string
- with `state=absent`, a package entry omits `attr`
- a package entry `attr` contains `#`
- a package entry contains `state`
- top-level `state` is not one of `present` or `absent`

The module de-duplicates exact desired targets before planning. With
`state=present`, desired target identity is:

- non-default package: normalized `flake_ref` plus `attr`
- default package: normalized `flake_ref` plus default-package marker

With `state=absent`, desired target identity is the requested profile element
name in `attr`.

Conflicting non-default desired targets fail early. A conflict is the same
`attr` requested from multiple normalized `flake_ref` values. Default-package
entries from different flakes are allowed.

## Matching Rules

The module uses `nix profile list --json --no-pretty` as the source of truth and
does not parse human-readable `nix profile list` output.

With `state=present`, an installed entry is an exact match when both conditions
are true:

- normalized desired `flake_ref` equals installed `originalUrl`
- normalized desired target attribute equals normalized installed `attrPath`

Desired `flake_ref` normalization:

- values containing `:` are kept as-is
- values starting with `/`, `./`, or `../` are kept as-is
- other values are prefixed with `flake:`

Installed `attrPath` normalization strips one leading prefix from:

- `packages.<system>.`
- `legacyPackages.<system>.`

If `attr` is omitted, the desired target is the flake's default package and is
matched internally as normalized attribute `default`.

With `state=absent`, the module matches installed entries by
`profile_name == attr`. It does not use `flake_ref` because `nix profile remove`
removes by profile element name, not by flake installable.

## State Semantics

### `state: present`

- If exactly one installed entry is an exact match, that package is unchanged.
- If conflicting installed non-default entries exist for the same normalized
  attr under a different flake ref, remove those conflicts first.
- If no exact match exists after conflict cleanup planning, include that package
  in a single `nix profile add --impure <installable...>` command.
- If exact-match lookup is ambiguous, fail.

### `state: absent`

- If an installed entry has `profile_name == attr`, include it in a single
  `nix profile remove <profile_element_name...>` command.
- If no installed entry has that profile name, that package is unchanged.

## Commands

The module lists installed entries once per module call:

```text
nix profile list --json --no-pretty
```

It uses these commands when changes are required:

- `nix profile add --impure <installable...>`
- `nix profile remove <profile_element_name...>`

All commands run with `NIXPKGS_ALLOW_UNFREE=1`.

## Return Values

The module returns:

- `changed`: aggregate changed state
- `command`: all executed or planned commands joined with `&&`
- `commands`: ordered list of executed or planned command strings
- `package_results`: one result for each de-duplicated package entry

Each `package_results` entry contains:

- `changed`
- `command`
- `commands`
- `installable`
- `matched`, when an installed exact match exists
- `conflicts`, when conflicting installed entries are removed or planned
- `stdout` / `stderr`, when commands produce output

## Check Mode

The module supports check mode.

Expected behavior:

- commands are planned but not executed
- `changed: true` when any requested package would change
- `commands` and `package_results[].commands` report the planned command strings

## Commit Message Policy

Commits for changes related to this spec or implementation should use the
Conventional Commits format.
