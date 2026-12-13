This Ansible project manages the user environment (userland) of the Linux hosts in `inventory/hosts.yaml`. Run it from a control node; `../install.sh` (dotbot) stays independent of it.

## Prerequisite

### Ansible tools

Nix provides Python and uv. When direnv loads `.envrc`, uv installs Ansible and ansible-lint from PyPI into a shared tool environment under `.direnv/uv/tools` and adds their executables to this shell's PATH. Existing `just` commands use these tools without activating a Python virtual environment.

After changing `.envrc`, run `direnv allow`. Tool versions are not pinned; loading the shell reuses installed tools without automatically upgrading them. Run `direnv exec . uv tool upgrade ansible` to update Ansible, ansible-lint, and their dependencies together. Ansible Galaxy and local collections are managed separately.

#### Tailscale

```text
curl -fsSL https://tailscale.com/install.sh | sh

# Start Tailscale!
sudo tailscale up
```

#### nix

```text
# Mounts /nix as separate subvolume
curl -fsSL https://install.determinate.systems/nix | sh -s -- install
```

## `ansible` 에서 다루지 않는 사항

- `bazzite` 와 같은 atomic distro 에서 SWAP 설정: <https://docs.bazzite.gg/Advanced/swapfile/> 를 참고하세요.

## Bun

Bun is installed outside this playbook. On `nyx` the NixOS system configuration provides it. Claude Code and nufmt are also installed by hand.

`user_cli_packages` manages only Bun global packages, listed in `user_cli_packages_bun_present` and `user_cli_packages_bun_absent`. It uses `bun` from `PATH` and never installs or upgrades the Bun runtime.

`user_systemd_units` manages `bun-global-update.timer`, which runs `bun update --global --latest` (including major versions). It inherits the CLI package update schedule: daily, with up to 12 minutes of randomized delay and persistent catch-up. If `bun --version` succeeds, the service and timer deploy. To disable the timer, set `user_systemd_units_bun_global_auto_update_enabled` to `false`. It defaults to `user_systemd_units_cli_package_auto_update_enabled`.

The service gets `bun` and `flock` from the user manager `PATH` imported by `user-env-import.service`, and it declares `Wants=` and `After=` for that service. It takes an exclusive lock at `%t/bun-update.lock` (under the systemd user runtime directory). When the command and its children exit, the lock releases. Do not delete the lock file during use. `user_systemd_units_bun_update_timeout_seconds` defaults to 1,800 seconds per run, including the network check, lock waiting, and execution.

Global updates read `user_systemd_units_bun_global_dir`. The default is `{{ user_env_bun_install }}/install/global`. If that directory has no `package.json`, the service skips the update. If you customize Bun's global package location, set the variable to that directory.

Inspect the timer with `systemctl --user list-timers bun-global-update.timer`. Run the update manually with `systemctl --user start bun-global-update.service` to retain locking.

## Cargo

`user_systemd_units` deploys `cargo-install-update.timer` only when both `cargo --version` and `cargo install-update --version` succeed. Otherwise it prints that cargo-update is missing, disables the timer, and removes the units; it never installs cargo-update into the `nix profile`. Install cargo-update by hand on a host that should run the timer: `cargo install --locked cargo-update` into `CARGO_HOME`, or a `nix profile` entry if you accept one there. `user_cli_packages` lists `cargo-update` in `user_cli_packages_nix_absent_default`, so a host without that manual install keeps the timer off.

Earlier versions downloaded a standalone Bun binary into `~/.local/share/bun/bin` and ran `bun upgrade --stable`. Remove `~/.local/share/bun/bin/bun` and `~/.local/share/bun/bin/bunx` once by hand. Keep `~/.local/share/bun/bin` on `PATH`, because Bun places global package executables there.

## NOTE

- `command -v xxx` 는 shell 로 감싸야 하는데, 이럴 경우 `ansible-lint` 가 불필요한 shell 사용이라고 경고. `which xxx` 사용
