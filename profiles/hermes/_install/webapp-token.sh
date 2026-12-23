#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

set -eu

dotfiles_root="$(cd -- "$(dirname -- "$0")/../../.." && pwd -P)"
# shellcheck source=SCRIPTDIR/../../../lib/sh/log.sh
. "$dotfiles_root/lib/sh/log.sh"

token_file="$HOME/.hermes/.webapp-token"

if [ -e "$token_file" ] || [ -L "$token_file" ]; then
    log INFO "Hermes web app token already exists"
    exit 0
fi

token="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"

umask 077
mkdir -p "$(dirname "$token_file")"
printf '%s\n' "$token" >"$token_file"
log NOTICE "Created $token_file; restart hermes-gateway.service to use it"
