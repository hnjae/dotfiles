---
name: navi-cheatsheet
description: "Write or review navi cheatsheets (`.cheat` files): which commands earn an entry, descriptions, variables and their suggestion lists, and checks that catch what navi drops without an error. Use whenever you create, extend, edit, review, or debug a `.cheat` file, or when the user asks to save a command to navi, even if they do not name the file format. Not for the notes of the separate `cheat` program (`cheat/cheatsheets/`)."
---

# navi cheatsheets

A cheatsheet lets the user find a command they half remember, fill in its values, and run it. The sheets live in `${XDG_DATA_HOME:-~/.local/share}/navi/cheats`.

Take the style from this file, not from the existing sheets: many predate these rules. When you add to a sheet, leave its other entries alone and report the problems you notice in them.

## Mode

- **Write** (create, add, fix, rewrite): edit the sheet, then run the checks below.
- **Review** (review, check, assess): edit nothing. Run the checks, then report findings as described under Review.

## What earns an entry

- Add a command the user runs but does not remember: a hard-to-recall flag combination, a pipeline, or a command that needs a value looked up first. Leave out what they type from memory (`git status`) and notes on how a tool works; those notes belong to `cheat`.
- Write one entry per task. Turn the value that varies into a variable instead of adding near-duplicate entries; write separate entries when the flags change what the command does.
- Confirm every flag and subcommand against the installed tool's `--help` or man page. If the tool is not installed, use its official documentation and say so in the report.
- Never put a credential in a sheet. Use a variable, or a command that reads the value from where it is stored.

## Layout

One file per command, named after the command the user types, not its package: `MP4Box.cheat` rather than `gpac.cheat`. Put the package name second in the tags. A pipeline goes in the file of the tool that does the main work.

- Folders are for the user's eye only; navi neither shows nor searches them. Look for the tool's sheet in every folder before you create one, then place a new sheet as described under Folders.
- Subcommands go in the tool's file, so that they share its variables. Split one off as `<tool>-<subcommand>.cheat` only when it has several entries and a suggestion list of its own, as in `git-stash.cheat`, and make `git-stash` its first tag.
- Programs from one package that are used on their own get separate files: `mkvmerge.cheat` and `mkvpropedit.cheat`. Keep a suite whose programs are used one after another for one job in a single file with the suite's name, such as `lvm.cheat` for `pvcreate`, `vgcreate`, and `lvcreate`. A wrapped command belongs to the program it is run for: `direnv exec . codex` goes in `codex.cheat`.
- Name a sheet `_<task>.cheat` only when no command stands for it: a recipe that chains several programs (`_copy.cheat`), or one that nobody would look up by its command (`_users.cheat`, which reads `/etc/passwd` with `cut`). Make the task, without the underscore, the first tag. A suite name such as `lvm` takes no underscore.
- A separate program with a hyphen in its name gets its own file: `nix-build.cheat` holds the old `nix-build`, while `nix build` and the other subcommands of the new CLI belong in `nix.cheat`.

```text
% systemctl

# Follow logs of a user unit
journalctl --user --follow --unit "<user_unit>"

# [!] Delete all stopped containers
podman container prune --force

$ user_unit: systemctl --user list-units --all --plain --no-legend --- --column 1
```

(The entries share one file here only to show the format.)

- Start with one `%` line whose first tag is the tool name, and keep that line unique across all sheets. The whole tag string is the scope of the `$` variables: two files with the same `%` line overwrite each other's variables. navi shows and searches only the first 10 characters of the tags.
- Put all `$` lines at the end of the file, after the entries.
- To reuse another sheet's variables, write `@` followed by that sheet's complete tag string.
- Use `;` for a note to whoever edits the sheet.

### Folders

- Group tools that make sense only inside one ecosystem under its name: `zfs/`, `nix/`, `systemd/`. Group all others by what they handle: `storage/`, `video-container/`, `network/`.
- When two folders fit, use the narrower one: `mkfs.btrfs` goes in `btrfs/`, not `storage/`.
- Create a folder when three sheets belong in it, and keep folders one level deep. Until then, leave the sheet at the top level; a sheet without related sheets stays there.
- Name a folder with a lowercase English noun, joined by `-`, that tells which sheets belong in it. Avoid names that accept anything, such as `utilities`, `tools`, or `misc`: such a folder grows until it groups nothing. Use a platform name such as `linux/` only for tools of the system itself that fit nowhere narrower.
- The user arranges the folders. Propose a move of existing sheets instead of making it while you work on something else.

## Descriptions

- Write in English, starting with a verb: `List listening TCP ports`.
- Keep the whole line after `#` within 45 characters. In an 80-column terminal navi cuts the rest, and the cut part cannot be searched either.
- Use the words the user would type when they have forgotten the command, so name the task and the object rather than the flag.
- Start with `[!]` when the command destroys data or is hard to undo. Plain `navi` runs the command as soon as the last value is filled in, and a prefix is never cut off.

## Commands

The same entry runs in two ways: `navi` passes it to `dash -c`, and the zsh widget puts it on the zsh prompt. Write what behaves the same in both:

- Use POSIX sh: no arrays, `[[ ]]`, `<(...)`, `<<<`, or `pipefail`.
- Quote every expansion and every literal that contains `?`, `*`, `[`, `!`, `#`, `^`, or `~`. dash splits an unquoted `$v` and zsh does not; zsh aborts on a glob without a match, such as an unquoted URL with `?`. The user's zsh sets `extendedglob`, so `nixpkgs#vim` and `.#app` are globs too. Leave `~` unquoted only where it must expand to the home directory.
- Call only programs, not the user's aliases or shell functions; dash has neither.
- Prefer long options where the tool has them, because the command is reread more often than it is typed.
- In a multi-line command, never start a line with `#`, `%`, `@`, or `;`. navi reads these as sheet syntax, even inside a ```` ``` ```` block, and cuts the command there. A line starting with `$` that contains `:` does the same outside such a block.

## Variables

- Name variables in lowercase `snake_case` after what they hold: `<branch>`, `<container_id>`. navi takes the value from an environment variable of the same name without asking, so `<HOME>` or `<EDITOR>` never prompts.
- Replace values left over from an example with variables: a package, file, host, device, address, or size that changes from run to run (`pi install billion-context` becomes `pi install "<package>"`). Do the same with a bare placeholder (`/dev/sdX`, `TOKEN_ID`) and with a shell variable that the user does not export (`"${VG_NAME}"`), which would run as an empty string. Keep a literal only when the entry is about that value, such as a tuned encoder setting or the one remote machine the user has; the description should then name it. To decide, ask whether the user would run exactly this command again.
- Give two different values two names. navi asks once per name and fills in every occurrence, so `dd if=<path> of=<path>` copies a file onto itself. Write `if="<source>" of="<target>"`.
- navi pastes the value in as text. Quote the variable (`"<path>"`) when a value can contain spaces or shell characters. Leave it unquoted when the user should be able to type `~`, a glob, or several words.
- Any `<word>` is a variable, including a redirection without spaces. Write `< in > out`, not `<in>out`. navi has no working escape for it. For a Nix lookup path, write `<nixpkgs/.>` instead of `<nixpkgs>`: it means the same, and navi does not match it.

### Suggestions

Add a `$` line only when the system can list the values (branches, units, containers, devices, installed packages, VMs). Leave free-form values (a message, a new name, a URL) without one, so that the user types them.

- To find the candidates, go through the entries that act on something that already exists: `remove`, `delete`, `switch`, `attach`, `start`, `stop`, `login`, `show`. For each one, look in the tool's help for a command that lists those things (`pi list` for `pi remove`), and run it to see its output before you write the filter. If you cannot run it, do not guess the format; report the entry instead.
- Use different names for an existing value and a new one: `<installed_package>` in `remove`, `<package>` in `install`. With one name, the install entry would offer what is already installed.
- Prefer machine-readable output (`--format`, `--json`, `--porcelain`) over columns meant for reading, where an empty column shifts the rest.
- A list does not stop the user from entering another value: Tab takes the typed text as it is, and Enter takes the highlighted line.
- The list command runs while the user is still choosing, so it must only read, finish quickly, need no `sudo`, and follow the POSIX rules above.
- Options go after ` --- `. navi splits the line at every `---`, so the list command itself must not contain that string.
- Useful options: `--column N` (with `--delimiter REGEX`) extracts one column and leaves the others visible for choosing; `--header-lines N` keeps the header out of the choices; `--prevent-extra` refuses values that are not listed.
- For several values use `--multi --expand`, and leave the variable unquoted: each value arrives in double quotes already. A `$` or backtick in a value is still expanded by the shell.
- To build one list from another value, use `$x` in the list command of `y`, and make sure `<x>` comes before `<y>` in the entry. If the entry itself does not need `x`, start it with `: <x>; `.

## Checks

navi exits 0 and prints no error when it drops entries, so a sheet that loads proves nothing. An option without its value (`--- --column`) discards the rest of that file, and a misspelled option is ignored.

`--print` never runs the selected command, but it does run the list commands. Read a sheet's `$` lines before you check it.

1. Render every entry you wrote or are reviewing. Give each variable a value through the environment, and use the description as the query:

   ```sh
   branch=main timeout 10 navi --path /abs/git.cheat --print --best-match --query 'Delete a merged branch' </dev/null
   ```

   The output must be the complete command of that entry: compare it with the sheet, because `--best-match` can return another entry with a similar description. If it does, use a more distinctive part of the description as the query. Empty output means that the entry was dropped or that its description is too long to match; partial output means that a line was read as sheet syntax. Always include the last entry, which shows that navi parsed the whole file.

2. Test each `$` line by setting `<name>__best=<filter>` instead of `<name>`. navi then runs the list command and takes the best match for the filter, so the output shows whether `--column`, `--delimiter`, and `--map` extract the right value. If the list is empty on this host, say that the line is untested.

3. Pass each rendered command to `shellcheck --shell=sh -` on standard input, and to `zsh -n`. Judge each finding: a missing shebang does not matter here. Neither tool reports an unquoted `nixpkgs#vim`, so check the quoting rule by eye.

4. Run a rendered command only when it just reads. For any other command, rely on the documentation check.

## Review

Look for, in this order:

1. entries that fail a check, or whose flags the tool does not have;
2. commands that do something other than their description says, and destructive ones without `[!] `;
3. commands that behave differently in dash and zsh, and unquoted values;
4. entries the user will not find: a description over 45 characters, or one that names the flag instead of the task;
5. entries that do not earn their place: trivial, duplicated, or obsolete;
6. example values left in place of variables. Read each command for them, because no check reports these: the command is valid and runs on the wrong target. If you cannot tell whether a literal is intended, list it as a question;
7. values typed by hand that the tool can list, found as described under Suggestions, and lists that are broken or offer the wrong things;
8. layout.

For each finding give `file:line`, what goes wrong for the user, and the replacement text. Then list what you could not test. If nothing is wrong, say so instead of filling the list with matters of taste.
