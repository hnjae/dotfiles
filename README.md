---
date: 2026-03-22T20:44:34+0900
lastmod: 2026-12-22T16:17:26+0900
---

> [!NOTE]
> `dotbot` 의 한계로 [XDG Base Directory Specification](https://specifications.freedesktop.org/basedir-spec/latest/)에서 정의한 XDG 경로의 기본값만을 사용한다. 예로 환경변수 `$XDG_CONFIG_HOME`를 조작해도 dotfiles에서는 대응하지 않는다.

## Prerequisite

- `git`
- `python3`

## Naming Convention

[AGENTS](./AGENTS.md) 문서 참고

## Install

```sh
dash -c 'git clone --recurse-submodules --shallow-submodules https://github.com/hnjae/dotfiles "$HOME/.local/share/dotfiles" && "$HOME/.local/share/dotfiles/install.sh"'

# OR using SSH

dash -c 'git clone --recurse-submodules --shallow-submodules git@github.com:hnjae/dotfiles "$HOME/.local/share/dotfiles" && "$HOME/.local/share/dotfiles/install.sh"'
```

## Bootstrap of New Machine


1. 1Password 로그인 및 설정
   - `Unlock using system authentication service` 키기
   - `Integrate with 1Password CLI` 키기
   - SSH Agent 설정
        - Ask approval for each new **application** 으로 설정하기
        - `$HOME/.config/1Password/ssh/agent.toml` 수정

1. Ansible 용 1Password service account 토큰 저장 ([Secret files](./AGENTS.md) 규칙 참고)

    ```sh
    dash -c 'umask 077; mkdir -p ~/.config/secrets/1password/service-account && op read "op://Critical/akoyn5dys7guq34cii2ywwqfpm/credential" >~/.config/secrets/1password/service-account/dotfiles'
    ```

1. sops age 키 배포 (`Critical` 볼트는 service account 가 읽지 못하므로 Ansible 이 배포하지 않도록 한다.)

    ```sh
    dash -c 'umask 077; mkdir -p ~/.config/sops/age && op read "op://Critical/ssh-home/age/private-key" >~/.config/sops/age/keys.txt'
    ```

1. `sudo tailscale up`

1. `install.sh` 실행.

1. IME 설정

1. 각종 서비스 로그인
    1. `gh auth login`
    1. `tea login add`
    1. `claude-code`
    1. `opencode` 등 에서 mcp 등 로그인.

1. Ansible 실행. 위 단계(1Password service account 토큰, `install.sh`, `gh auth login`)가 끝난 뒤에 한다. `gh` 로그인이 필요하다.

    ```sh
    cd ~/.local/share/dotfiles/ansible
    just check-host "$(hostname)"  # dry run
    just self
    ```

    `just self` 는 `hostname` 이 이름인 머신의 모든 인벤토리 계정(`*@<hostname>`)에 적용한다. 새 머신이면 먼저 `ansible/inventory/hosts.yaml` 에 `<user>@<hostname>` 을 추가하고, `ansible/site.yaml` 에 play 를, 필요하면 `ansible/inventory/host_vars/` 에 변수를 추가한다.
