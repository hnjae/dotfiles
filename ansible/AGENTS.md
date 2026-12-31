# Ansible Guidelines

## Build, Test, and Development Commands

Use `just` for common workflows:

- `just all`: run `site.yaml`, then `secrets.yaml`, for every host.
- `just deploy nyx`: run `site.yaml`, then `secrets.yaml`, for every managed account on a machine; `just deploy hnjae@nyx` targets a single inventory account. If a host fails in `site.yaml`, Ansible does not start `secrets.yaml`.
- `just self`: `just deploy` for the current machine, over SSH.
- `just reachable`: run both playbooks for every host that answers a ping, skipping hosts that are down.
- `just site nyx`: run only `site.yaml`, with the same targets as `just deploy`.
- `just secrets`: run `secrets.yaml`, which deploys secret files from 1Password; `just secrets --limit hnjae@nyx` targets one account.
- `just tag packages`: run only one role or tagged section.
- `treefmt ansible`: run repository formatters for Ansible files.
- `just lint`: run linters.
- `just check-diff`: dry-run every host with `--check --diff`; `just check-host hnjae@nyx`: dry-run a machine or a single inventory account.

Inventory accounts are named `user@host`. Every inventory host runs NixOS, so no run uses `become`: the only `become` task installs Cargo build dependencies outside NixOS.

## Command Style Guidelines

- Use long-form flags in commands written anywhere in the repository, including scripts, Ansible files, systemd units, and similar command definitions.
- Prefer `--long-flag` over short aliases such as `-x` whenever the command supports it.
- Use short flags only when there is no long-form equivalent or the upstream syntax specifically requires the short form.

## Testing Guidelines

There is no unit-test suite; verification is lint- and dry-run-based.

## Playbook Execution Guidelines

- Do not run a playbook against real hosts (`just all`, `just secrets`, `just reachable`, `just self`, `just deploy`, `just site`, `just tag`, or direct `ansible-playbook` without `--check`). Applying changes to managed machines is a human-run step.
- Verification by agents is lint- and dry-run-based only (`just lint`, `just check-diff`, `just check-host <target>`).

## Security & Configuration Tips

This directory is part of the public dotfiles repository. Never commit a secret, even encrypted (no ansible-vault or sops files): an encrypted file in public history stays open to offline attacks. Read secrets at run time with 1Password lookups (`community.general.onepassword*`). The lookups run on the control node and authenticate with a service account token: the `justfile` exports `OP_SERVICE_ACCOUNT_TOKEN` from `$XDG_CONFIG_HOME/secrets/1password/service-accounts/dotfiles` when that file exists, else keeps the variable from the environment. The 1Password desktop-app integration cannot serve processes that Ansible starts. Review host-specific values carefully before changing `inventory/host_vars/`.

## Role Design Guidelines

- Name a role that deploys values read from 1Password `user_secrets_<target>`, and list it only in `secrets.yaml`, never in `site.yaml`. Such a role must not depend on `user_env` or another `site.yaml` role, so that a key rotation runs nothing else.
- Keep roles in `roles/` as inventory-agnostic as practical.
- Avoid tightly coupling a role to a specific `inventory/` layout, host name, or host/group-specific variable structure.
- Prefer role defaults, documented inputs, and playbook/group/host var overrides so the same role can be reused across inventories.
- Do not introduce variable branching without a strong reason. Prefer embedding one-off values directly in tasks unless the value is reused, expected to vary by inventory/host, or materially improves clarity.
