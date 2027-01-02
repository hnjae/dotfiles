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

# Check that every file of modules/ has a valid place and every submodule a URL.
[group('ci')]
layout-check:
    ./dots check
    git submodule status >/dev/null

# Show how this home directory differs from the repository.
status:
    ./dots status

# Run the ci recipe of every subproject's justfile, in that directory.
[group('ci')]
subprojects-ci:
    #!/usr/bin/env bash
    set -euo pipefail

    cd "{{ justfile_directory() }}"

    while IFS= read -r justfile; do
        case "$justfile" in
        */*) ;;
        *) continue ;; # the root justfile is the driver
        esac

        # Look for ci before calling it: with `set fallback`, a missing one
        # resolves to the root's ci, which would call this recipe again.
        state="$(just --dump --dump-format json --justfile "$justfile" |
            jq -r 'if .recipes.ci or .aliases.ci then "ci"
                elif any(.recipes[].attributes[]?; type == "object" and .group == "ci") then "missing"
                else "none" end')"

        case "$state" in
        ci)
            echo "==> ${justfile%/*}"
            (cd "${justfile%/*}" && just ci)
            ;;
        missing)
            echo "$justfile: has recipes in the ci group but no ci recipe" >&2
            exit 1
            ;;
        esac
    done < <(git ls-files '*justfile')

# Run the repo-wide checks, each subproject's ci, and the tests.
[group('ci')]
ci: layout-check lint subprojects-ci agent-skills-test navi-grammar-test

update-submodules:
    scripts/update-submodules.sh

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
    modules/nvim/scripts/plugin-restore.sh

[group('skills')]
agent-skills-update:
    tools/agent-skills/agent-skills.py update

[group('skills')]
agent-skills-restore:
    tools/agent-skills/agent-skills.py restore

[group('skills')]
agent-skills-test:
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tools/agent-skills/src python3 -m pytest -p no:cacheprovider tools/agent-skills/tests

[group('navi')]
navi-grammar-test:
    cd modules/navi/tree-sitter && tree-sitter test

[group('nvim')]
nvim-plugin-sync:
    modules/nvim/scripts/plugin-sync.sh
    git reset
    git add -- modules/nvim/link/config/nvim/lazy-lock.json
    git commit -m "build(nvim): update lazy-lock.json"
