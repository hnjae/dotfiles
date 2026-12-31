---
date: 2026-03-22T20:44:34+0900
lastmod: 2026-12-31T16:52:15+0900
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

## Claude 에서 skill 사용

이 repo 는 [`.claude-plugin/marketplace.json`](./.claude-plugin/marketplace.json) 으로 plugin marketplace `hnjae` 를 제공한다. 그 안의 plugin `hnjae` 는 authored skill 중 `marketplace.json` 의 `skills` 목록에 적은 것만 노출한다. 클라우드에 노출할 skill 을 바꾸려면 이 목록을 수정하고 push 한다.

- 클라우드 세션: [claude.ai/customize/plugins](https://claude.ai/customize/plugins) 에서 marketplace `hnjae/dotfiles` 를 추가하고 plugin `hnjae` 를 켠 뒤, 새 세션을 연다. 클라우드 세션은 `~/.claude/skills/` 와 repo 의 `extraKnownMarketplaces` 를 읽지 않으므로 이 방법만 동작한다.
- 다른 머신의 Claude Code CLI: `/plugin install hnjae --marketplace hnjae/dotfiles`. 이 dotfiles 를 설치한 머신은 `agent-skills.py sync` 가 같은 skill 을 `~/.claude/skills/` 에 링크하므로 필요 없다.

plugin 으로 받은 skill 은 `hnjae:git-commit` 처럼 plugin 이름이 앞에 붙는다. `~/.claude/CLAUDE.md` 는 클라우드에 넘어가지 않으므로, 클라우드에서는 각 skill 의 `description` 만으로 skill 이 선택된다.

## Bootstrap of New Machine

1. 1Password 로그인 및 설정
   - `Unlock using system authentication service` 키기
   - `Integrate with 1Password CLI` 키기
   - SSH Agent 설정
        - Ask approval for each new **application** 으로 설정하기
        - `$HOME/.config/1Password/ssh/agent.toml` 수정

1. Ansible 용 1Password service account 토큰 저장 ([Secret files](./AGENTS.md) 규칙 참고)

    ```sh
    dash -c 'umask 077; mkdir -p ~/.config/secrets/1password/service-accounts && op read "op://Critical/akoyn5dys7guq34cii2ywwqfpm/credential" >~/.config/secrets/1password/service-accounts/dotfiles'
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
        1. OAuth 를 사용한다면 ssh 로 tunnel 하고: `tea login add --oauth --url "https://git.hnjae.org" --name git.hnjae.org --redirect-url "http://127.0.0.1:43013"`
    1. `claude-code`
    1. `opencode` 등 에서 mcp 등 로그인.

1. Ansible 실행. 위 단계(1Password service account 토큰, `install.sh`, `gh auth login`)가 끝난 뒤에 한다. `gh` 로그인이 필요하다.

    ```sh
    cd ~/.local/share/dotfiles/ansible
    just check-host "$(hostname)"  # dry run
    just self
    ```

   `just self` 는 `hostname` 이 이름인 머신의 모든 인벤토리 계정(`*@<hostname>`)에 적용한다. 새 머신이면 먼저 `ansible/inventory/hosts.yaml` 에 `<user>@<hostname>` 을 추가하고, `ansible/site.yaml` 에 play 를, 필요하면 `ansible/inventory/host_vars/` 에 변수를 추가한다.

1. T3 Code 서버 설치 (`iris` 처럼 원격에서 접속할 머신만). Ansible 이 텔레메트리를 끄는 환경 변수를 배포하므로 Ansible 실행 뒤에 한다.

    ```sh
    curl -fsSL https://t3.codes/install.sh | sh
    t3 up --lan --connect  # user service 설치, T3 Connect 로그인
    t3 connect status
    ```

   - 서버에는 Nix 의 `t3code` 를 설치하지 않는다. `t3 up` 의 서비스는 `~/.t3/runtime` 에 따로 받은 공식 배포판을 실행하므로, `t3` 명령과 서버의 버전이 어긋난다.
   - 업데이트는 `t3 update` 로 한다. 서비스가 재시작되면서 실행 중인 에이전트 작업이 끊긴다.
   - 데스크톱 앱(`t3code-desktop`)은 Ansible 의 `user_gui_packages` 가 설치한다.

1. T3 Code 에 Maki 등록: Settings → Providers → Add provider → `Set up manually` → `Run a local command`
   - Command: `maki`
   - Arguments: `acp` (Command 칸에 `maki acp` 로 합쳐 쓰면 실행되지 않는다)
   - Label: `Maki`
