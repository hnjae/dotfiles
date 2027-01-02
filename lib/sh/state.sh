# shellcheck shell=sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

# Skip-if-unchanged state for `setup/` scripts. A step hashes its inputs,
# skips when the hash matches the one it saved after its last successful run,
# and saves the new hash once it succeeds. A timestamp sentinel would run once
# and never again.

dotfiles_state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles"

hash_stdin() {
    if command -v xxhsum >/dev/null 2>&1; then
        xxhsum | awk '{print $1}'
    elif command -v sha256sum >/dev/null 2>&1; then
        sha256sum | awk '{print $1}'
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 | awk '{print $1}'
    else
        echo "ERROR: sha256sum or shasum is required" >&2
        exit 1
    fi
}

hash_file() {
    hash_stdin <"$1"
}

# Hash every file below a directory in a stable order, following symlinks: a
# live configuration directory holds links. Extra arguments are passed to find as
# predicates, so callers can skip build products. Prints nothing when the
# directory is missing.
hash_tree() {
    if [ ! -d "$1" ]; then
        return 0
    fi
    _dir=$1
    shift
    find -L "$_dir" -type f "$@" -print0 |
        LC_ALL=C sort -z |
        xargs -0 -r cat |
        hash_stdin
}

# state_is_current <name> <hash>: succeed when <hash> is the one last saved
# under <name>.
state_is_current() {
    [ -f "$dotfiles_state_dir/$1" ] &&
        [ "$(cat "$dotfiles_state_dir/$1")" = "$2" ]
}

# state_save <name> <hash>
state_save() {
    mkdir -p "$dotfiles_state_dir"
    printf '%s\n' "$2" >"$dotfiles_state_dir/$1"
}
