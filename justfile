#!/usr/bin/env -S just --justfile

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

set unstable
set lazy

alias fmt := format

hostname := `hostname`

_:
    @just --list

[group('ci')]
format:
    treefmt

[group('ci')]
format-check:
    treefmt --ci

[group('ci')]
lint:
    prek validate-config prek.toml
    prek run --config prek.toml --all-files
    prek run --config prek.toml --all-files --hook-stage manual

# Run every ci-tagged recipe in each profile's justfile, in that directory.
[group('ci')]
verify:
    #!/usr/bin/env bash
    set -euo pipefail

    cd "{{ justfile_directory() }}"

    while IFS= read -r justfile; do
        case "$justfile" in
        */*) ;;
        *) continue ;; # the root justfile is the driver
        esac

        recipes="$(just --dump --dump-format json --justfile "$justfile" |
            jq -r '.recipes[] | select(any(.attributes[]?; .group == "ci")) | .name')"
        [ -n "$recipes" ] || continue

        while IFS= read -r recipe; do
            echo "==> ${justfile%/*}: $recipe"
            (cd "${justfile%/*}" && just "$recipe")
        done <<<"$recipes"
    done < <(git ls-files '*justfile')

# Run the repo-wide checks, each profile's own checks, and the tests.
[group('ci')]
ci: lint verify agent-skills-test navi-grammar-test

update-submodules:
    lib/update-submodules.sh

sync-submodules:
    git submodule foreach --recursive 'git reset --hard && git clean -fd'
    git submodule sync --quiet --recursive  # URL Update
    git submodule update --init --recursive # 실제 코드 가져오기

update-dotfiles:
    git fetch --all --prune
    git reset --hard origin/main
    git submodule sync --recursive
    git submodule update --init --recursive --force
    git clean -ffd
    git submodule foreach --recursive 'git reset --hard'
    git submodule foreach --recursive 'git clean -ffd'
    ./install.sh

commit:
    #!/bin/sh

    set -eu

    if git diff --cached --quiet --exit-code; then
        echo "Nothing to commit."
        exit 0
    fi

    echo ""
    git -c color.ui=always diff --staged --compact-summary
    echo ""

    echo "> commit? [y/Any]: " > /dev/stderr

    stty -icanon -echo
    eval "response=$(dd bs=1 count=1 2>/dev/null)"
    stty icanon echo

    echo ""

    case "$response" in
    "y") ;; # catch
    *)
            echo "O.k., not committing."
            exit 0
            ;;
    esac

    git commit --no-verify -m '{{ hostname }}: {{ datetime("%Y-%m-%dT%H:%M:%S%Z") }}'

[group('nvim')]
nvim-plugin-restore:
    lib/nvim-plugin-restore.sh

[group('skills')]
agent-skills-update:
    profiles/common/_install/agent-skills.py update

[group('skills')]
agent-skills-restore:
    profiles/common/_install/agent-skills.py restore

[group('skills')]
agent-skills-test:
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=lib/agent-skills/src python3 -m pytest -p no:cacheprovider lib/agent-skills/tests

[group('navi')]
navi-grammar-test:
    cd lib/tree-sitter-navi && tree-sitter test

[group('nvim')]
nvim-plugin-sync:
    lib/nvim-plugin-sync.sh
    git reset
    git add -- profiles/common/xdg-config-home/nvim/lazy-lock.json
    git commit -m "build(nvim): update lazy-lock.json"
