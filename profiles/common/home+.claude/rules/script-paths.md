# Running scripts you wrote

When you run a script with a shell, write its absolute path literally: `bash /home/.../scratchpad/check.sh`. Do the same inside a wrapper, such as `nix develop --command bash /home/.../scratchpad/check.sh`.

cc-safety-net stops a command when it cannot tell what a shell will run (rule `analysis.dynamic-shell-source`): it denies the call or prompts the user, and a prompt stalls an unattended run. Measured with cc-safety-net 2.10.3 on 2026-12-27, these are stopped:

- `S=/path; nix develop --command bash $S/check.sh`: a variable in the path, behind a wrapper
- `D=$(mktemp -d); bash $D/check.sh`: a path that comes from command output
- `cat check.sh | bash` and `bash < check.sh`: a script on standard input

For a new directory, create it under the scratchpad with a fixed name instead of `mktemp -d`.
