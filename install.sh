#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2027 KIM Hyunjae

set -eu

script_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"

# shellcheck source=SCRIPTDIR/lib/sh/log.sh
. "${script_dir}/lib/sh/log.sh"

if ! command -v python3 >/dev/null 2>&1; then
    log ERR "python3 is not installed on your system"
    exit 1
fi

cd "$script_dir"

git submodule sync --quiet --recursive
git submodule update --init --recursive

exec ./dots install "$@"
