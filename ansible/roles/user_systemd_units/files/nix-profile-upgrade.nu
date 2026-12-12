#!/usr/bin/env nu
# Managed by Ansible.

# Upgrade nix profile elements one by one, so that a single failing element
# does not cancel the remaining upgrades.
#
# NOTE: `--refresh` is intentionally not passed; cached flake metadata is
# reused across elements, which keeps per-element invocations cheap.

def log [message: string] {
    print --stderr $message
}

def info [message: string] {
    log $"INFO: ($message)"
}

def err [message: string] {
    log $"ERR: ($message)"
}

def main [] {
    let found = which nix
    let nix_bin = $env.NIX_PROFILE_UPGRADE_NIX_PATH?
        | default (if ($found | is-empty) { "" } else { $found | first | get path })

    if ($nix_bin | is-empty) {
        err "nix not found"
        exit 127
    }

    let listed = do { ^$nix_bin profile list --json } | complete
    if $listed.exit_code != 0 {
        err $"nix profile list failed:\n($listed.stderr)"
        exit $listed.exit_code
    }

    let elements = $listed.stdout | from json | get elements? | default {}

    if not (($elements | describe) | str starts-with "record") {
        err "unsupported nix profile list format: elements is not a record"
        exit 1
    }

    # Elements without originalUrl were not installed from a flake reference
    # and cannot be upgraded (mirrors `nix profile upgrade --all` semantics).
    let names = $elements
        | transpose name meta
        | where { |it| $it.meta.originalUrl? != null }
        | get name

    if ($names | is-empty) {
        info "no upgradable elements found"
        exit 0
    }

    mut failed = []
    mut upgraded = 0

    for name in $names {
        info $"upgrading ($name)"
        # stdio is inherited so build progress streams into the journal
        let ok = try { ^$nix_bin profile upgrade --impure $name; true } catch { false }
        if $ok {
            $upgraded += 1
        } else {
            err $"failed to upgrade ($name)"
            $failed = $failed | append $name
        }
    }

    info $"upgraded ($upgraded) of ($names | length) elements"

    if ($failed | is-not-empty) {
        err $"failed elements: ($failed | str join ', ')"
        exit 1
    }
}
