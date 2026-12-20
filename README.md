---
date: 2026-03-22T20:44:34+0900
lastmod: 2026-12-20T11:08:58+0000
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
git clone --recurse-submodules --shallow-submodules git@github.com:hnjae/dotfiles ~/.local/share/dotfiles && \
    ~/.local/share/dotfiles/install.sh

# OR

git clone --recurse-submodules --shallow-submodules 'https://github.com/hnjae/dotfiles' ~/.local/share/dotfiles && \
    ~/.local/share/dotfiles/install.sh
```

## Bootstrap

1. `install.sh` 실행.

1. 1Password 로그인 및 설정
   - `Unlock using system authentication service` 키기
   - `Integrate with 1Password CLI` 키기
   - SSH Agent 설정
        - Ask approval for each new **application** 으로 설정하기
        - `$HOME/.config/1Password/ssh/agent.toml` 수정

1. Ansible 용 1Password service account 토큰 저장 ([Secret files](./AGENTS.md) 규칙 참고)

    ```sh
    (
        umask 077
        mkdir --parents ~/.config/secrets/1password/service-account
        op read 'op://Critical/akoyn5dys7guq34cii2ywwqfpm/credential' >~/.config/secrets/1password/service-account/dotfiles
    )
    ```

1. 각종 서비스 로그인
    1. `gh auth login`
    1. `tea login add`
    1. `opencode` 등 에서 mcp 등 로그인.
