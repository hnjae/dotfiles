#!/bin/sh
# Managed by Ansible.

systemctl_bin="$(command -v systemctl || true)"
if [ "$systemctl_bin" = "" ]; then
    printf '%s\n' "systemctl not found" >&2
    exit 127
fi

if [ "${XDG_CONFIG_HOME:-}" != "" ]; then
    user_env_config_home="$XDG_CONFIG_HOME"
elif [ "${HOME:-}" != "" ]; then
    user_env_config_home="${HOME}/.config"
else
    printf '%s\n' "XDG_CONFIG_HOME and HOME are not set" >&2
    exit 1
fi

for user_env_file in "${user_env_config_home}/env.d"/*.sh; do
    [ -r "$user_env_file" ] || continue
    # shellcheck disable=SC1090
    . "$user_env_file"
done

export PATH
exec "$systemctl_bin" --user import-environment PATH
