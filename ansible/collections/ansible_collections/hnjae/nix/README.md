# hnjae.nix

Custom Ansible collection for repo-local Nix helpers.

Currently provided content:

- `hnjae.nix.profile_package`: manage user-level `nix profile` entries.

## Module

`hnjae.nix.profile_package` manages user-level `nix profile` entries from a
list of package mappings.

Arguments:

- `packages`: list of package mappings to manage
- `packages[].flake_ref`: flake reference to install from when `state: present`,
  defaults to `nixpkgs`
- `packages[].attr`: with `state: present`, logical package attribute path; omit
  to target the flake's default package
- `packages[].attr`: with `state: absent`, Nix profile element name to remove
- `state`: `present` or `absent`, applied to every package entry

Examples:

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

- name: Install default packages from Git flakes
  hnjae.nix.profile_package:
    packages:
      - flake_ref: git+ssh://hnjae@eris/srv/git/utils.git
      - flake_ref: git+ssh://hnjae@eris/srv/git/na-utils.git
    state: present

- name: Remove packages
  hnjae.nix.profile_package:
    packages:
      - attr: brave
      - attr: obsidian
    state: absent
```

## Notes

- `state` is top-level only, matching Ansible package module conventions.
- Exact duplicate desired package entries are de-duplicated.
- Conflicting non-default package entries with the same `attr` from different
  flake refs fail before changing the profile.
- The module matches installed entries via `nix profile list --json`.
- Default packages are matched without exposing Nix's verbose installed element
  name in the public interface.
- `state: absent` removes by Nix profile element name, not by flake ref or
  installable.
- This repository always evaluates installs with `NIXPKGS_ALLOW_UNFREE=1` and
  `--impure`.
