#!/bin/sh
# Managed by Ansible.

set -eu

if [ "${XDG_CACHE_HOME:-}" != "" ]; then
    cache_home="$XDG_CACHE_HOME"
elif [ "${HOME:-}" != "" ]; then
    cache_home="${HOME}/.cache"
else
    printf '%s\n' "XDG_CACHE_HOME and HOME are not set" >&2
    exit 1
fi

devenv_bin="${DEVENV_GC_DEVENV_PATH:-}"
if [ "$devenv_bin" = "" ]; then
    devenv_bin="$(command -v devenv || true)"
fi

if [ "$devenv_bin" = "" ]; then
    printf '%s\n' "devenv not found" >&2
    exit 127
fi

if [ ! -x "$devenv_bin" ]; then
    printf '%s\n' "devenv is not executable: ${devenv_bin}" >&2
    exit 126
fi

cache_namespace="${DEVENV_GC_WRAPPER_NAMESPACE:-homelab-infra/devenv-gc}"
cache_parent="${cache_home}/${cache_namespace}"
workdir=""

cleanup() {
    if [ "$workdir" != "" ]; then
        rm --recursive --force "$workdir"
    fi
}

trap cleanup 0

mkdir --parents "$cache_parent"
workdir="$(mktemp --directory "${cache_parent}/project.XXXXXXXXXX")"
printf '%s\n' \
    '{ pkgs, ... }: {' \
    '  packages = [ ];' \
    '}' \
    >"${workdir}/devenv.nix"

cd "$workdir"

# NOTE: `--verbose` does not prints useful information <devenv 2.1.2; 2026-06-25>
"$devenv_bin" gc --no-tui
