# @madsoftwaredev/opencode-direnv

This copy is vendored into a dotfiles repository and loads from
`~/.config/opencode/plugins/direnv/`. The command below installs the upstream
package, not this copy; see `NOTICE.md` for provenance.

```sh
opencode plugin add @madsoftwaredev/opencode-direnv
```

Loads the command's direnv environment through V2's `shell.create.before` hook.
The active plugin ID is `direnv`.

Requires `direnv` on the OpenCode service's PATH and an approved `.envrc`:

```sh
cd /path/to/project
direnv allow
```

Each shell invocation runs `direnv export json` in the command's working directory. OpenCode 2.4.2 hands the hook a relative `workdir` unresolved, so the plugin resolves it against the location directory (the directory the session was started in) and rejects it when the result is not a directory; prefer absolute paths after moving a session.
direnv handles parent-directory lookup, watched files, PATH changes, variable
removal, and unloading an inherited environment from another project. Values
are applied only to that shell invocation, never to the shared service's
`process.env`. There is no plugin cache, so edits and approval changes take
effect on the next command.

When loading fails, the plugin reads `direnv status --json` instead of direnv's stderr to find whether an `.envrc` is blocked. It approves a blocked `.envrc` when another checkout of the same git repository (`git worktree list`) has a byte-identical `.envrc` at the same relative path that direnv currently allows; a denied checkout never counts. This is why worktrees start blocked: direnv keys an approval on the path and the content. Nothing else is approved automatically, and identical bytes do not guarantee identical behavior, because an `.envrc` can depend on its directory or source other files. Set `WORKTREE_ALLOW` in `index.ts` to `false` to require an explicit approval in every worktree.

The plugin also registers the `/direnv-allow` command, which runs `direnv allow` for the `.envrc` direnv finds in the plugin's location directory and reports the result as a synthetic session message. It never runs the `.envrc` itself, and it exists because a blocked directory cannot run `direnv allow` through the shell tool: the hook fails before the command starts.

This covers commands using OpenCode's shell hook. Provider credentials, config
environment substitutions, and MCP processes have separate lifecycles. A `cd`
inside a shell command does not rerun the hook; select the command's `workdir`
or use `direnv exec /path/to/project command` explicitly.

Loading errors are reported without including environment values or `.envrc`
output. Loading has a 60-second timeout.

This plugin uses the V2 `@opencode/plugin` API. The older
`@simonwjackson/opencode-direnv` package uses V1's plugin API and fails to load
in V2.

## Local tests

Requires Bun, `git`, and `direnv`:

```sh
bun test ./index.test.js
```

Tests use temporary projects and a separate direnv approval store.

## License

This copy is distributed under AGPL-3.0-or-later. The upstream MIT notice is
in `NOTICE.md`.
