# Repository Guidelines

## Build, Test, and Development Commands

Use `just` for common workflows:

- `just all`: run `site.yaml` for every host.
- `just self`: apply the playbook to the current machine over SSH.
- `just deploy nyx`: target every managed account on a machine; `just deploy hnjae@nyx` targets a single inventory account.
- `just tag packages`: run only one role or tagged section.
- `treefmt ansible`: run repository formatters for Ansible files.
- `just lint`: run linters.
- `just ansible-check-diff`: dry-run every host with `--check --diff`; `just ansible-check-host hnjae@nyx`: dry-run a machine or a single inventory account.

Inventory accounts are named `user@host`. Only the `admin@nyx` account uses `become`; it is configured with NOPASSWD sudo in the NixOS system configuration (outside this repository), so runs never prompt for a become password.

## Command Style Guidelines

- Use long-form flags in commands written anywhere in the repository, including scripts, Ansible files, systemd units, and similar command definitions.
- Prefer `--long-flag` over short aliases such as `-x` whenever the command supports it.
- Use short flags only when there is no long-form equivalent or the upstream syntax specifically requires the short form.

## Testing Guidelines

There is no unit-test suite; verification is lint- and dry-run-based.

## Playbook Execution Guidelines

- Do not run the playbook against real hosts (`just all`, `just self`, `just deploy`, `just tag`, or direct `ansible-playbook` without `--check`). Applying changes to managed machines is a human-run step.
- Verification by agents is lint- and dry-run-based only (`just lint`, `just ansible-check-diff`, `just ansible-check-host <target>`).

## Security & Configuration Tips

This directory is part of the public dotfiles repository. Never commit a secret, even encrypted (no ansible-vault or sops files): an encrypted file in public history stays open to offline attacks. Read secrets at run time with 1Password lookups (`community.general.onepassword*`). Review host-specific values carefully before changing `inventory/host_vars/`.

## Role Design Guidelines

- Keep roles in `roles/` as inventory-agnostic as practical.
- Avoid tightly coupling a role to a specific `inventory/` layout, host name, or host/group-specific variable structure.
- Prefer role defaults, documented inputs, and playbook/group/host var overrides so the same role can be reused across inventories.
- Do not introduce variable branching without a strong reason. Prefer embedding one-off values directly in tasks unless the value is reused, expected to vary by inventory/host, or materially improves clarity.
