#!/bin/sh

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

# Pins the shortcuts that differ from the KDE defaults. kglobalshortcutsrc itself
# is not linked from this repository: KWin rewrites it at run time, flips the
# direction of its $InverseAction pairs, and adds shortcuts that apps register.

set -eu

script_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"

# shellcheck source=SCRIPTDIR/../../../lib/sh/log.sh
. "${script_dir}/../../../lib/sh/log.sh"

if ! command -v kwriteconfig6 >/dev/null 2>&1 ||
    ! command -v kreadconfig6 >/dev/null 2>&1; then
    log ERR "kwriteconfig6 and kreadconfig6 are required to apply KDE shortcuts"
    exit 1
fi

file="kglobalshortcutsrc"
changed=0

# set_shortcut <component> <action> <keys> <default keys> <display name>
# Separate alternative keys with \t. A key that contains a comma is not supported.
set_shortcut() {
    _keys="$(printf '%b' "$3")"
    _entry="$(kreadconfig6 --file "$file" --group "$1" --key "$2")"
    if [ "${_entry%%,*}" = "$_keys" ]; then
        return 0
    fi

    # KDE owns the default keys and the display name, so keep them when present.
    case "$_entry" in
    *,*) _rest="${_entry#*,}" ;;
    *) _rest="$(printf '%b' "$4"),$5" ;;
    esac
    kwriteconfig6 --file "$file" --group "$1" --key "$2" "${_keys},${_rest}"
    changed=$((changed + 1))
}

# set_launcher <desktop file> <keys>
set_launcher() {
    _keys="$(printf '%b' "$2")"
    _entry="$(kreadconfig6 --file "$file" --group services --group "$1" --key _launch)"
    if [ "$_entry" = "$_keys" ]; then
        return 0
    fi
    kwriteconfig6 --file "$file" --group services --group "$1" --key _launch "$_keys"
    changed=$((changed + 1))
}

set_shortcut 'KDE Keyboard Layout Switcher' 'Switch to Last-Used Keyboard Layout' 'none' 'Meta+Alt+L' 'Switch to Last-Used Keyboard Layout'
set_shortcut 'KDE Keyboard Layout Switcher' 'Switch to Next Keyboard Layout' 'none' 'Meta+Alt+K' 'Switch to Next Keyboard Layout'

set_shortcut 'ksmserver' 'Lock Session' 'Screensaver\tMeta+Shift+L' 'Screensaver\tMeta+L' 'Lock Session'

set_shortcut 'kwin' 'Cube' 'none' 'Meta+C' 'Toggle Cube'
set_shortcut 'kwin' 'Expose' 'none' 'Ctrl+F9\tMeta+F9' 'Toggle Present Windows (Current desktop)'
set_shortcut 'kwin' 'ExposeAll' 'none' 'Launch (C)\tCtrl+F10\tMeta+F10' 'Toggle Present Windows (All desktops)'
set_shortcut 'kwin' 'ExposeClass' 'none' 'Ctrl+F7\tMeta+F7' 'Toggle Present Windows (Window class)'
set_shortcut 'kwin' 'Switch to Desktop 1' 'Ctrl+F1\tCtrl+F9' 'Ctrl+F1\tMeta+F1' 'Switch to Desktop 1'
set_shortcut 'kwin' 'Switch to Desktop 2' 'Ctrl+F2\tCtrl+F10' 'Ctrl+F2\tMeta+F2' 'Switch to Desktop 2'
set_shortcut 'kwin' 'Switch to Desktop 3' 'Ctrl+F3\tCtrl+F11' 'Ctrl+F3\tMeta+F3' 'Switch to Desktop 3'
set_shortcut 'kwin' 'Switch to Desktop 4' 'Ctrl+F4\tCtrl+F12' 'Ctrl+F4\tMeta+F4' 'Switch to Desktop 4'
set_shortcut 'kwin' 'Switch to Next Desktop' 'Meta+PgDown' 'none' 'Switch to Next Desktop'
set_shortcut 'kwin' 'Switch to Previous Desktop' 'Meta+PgUp' 'none' 'Switch to Previous Desktop'
set_shortcut 'kwin' 'Switch to Screen Above' 'Meta+Ctrl+Alt+K\tMeta+Ctrl+Alt+Up' 'none' 'Switch to Screen Above'
set_shortcut 'kwin' 'Switch to Screen Below' 'Meta+Ctrl+Alt+J\tMeta+Ctrl+Alt+Down' 'none' 'Switch to Screen Below'
set_shortcut 'kwin' 'Switch to Screen to the Left' 'Meta+Ctrl+Alt+H\tMeta+Ctrl+Alt+Left' 'none' 'Switch to Screen to the Left'
set_shortcut 'kwin' 'Switch to Screen to the Right' 'Meta+Ctrl+Alt+L\tMeta+Ctrl+Alt+Right' 'none' 'Switch to Screen to the Right'
set_shortcut 'kwin' 'Walk Through Windows (Reverse)' 'Alt+Shift+Tab' 'Alt+Shift+Tab\tMeta+Shift+Tab' 'Walk Through Windows (Reverse)'
# shellcheck disable=SC2016 # The backtick is a key name.
set_shortcut 'kwin' 'Walk Through Windows of Current Application' 'Alt+`' 'Alt+`\tMeta+`' 'Walk Through Windows of Current Application'
set_shortcut 'kwin' 'Walk Through Windows of Current Application (Reverse)' 'Alt+~' 'Alt+~\tMeta+~' 'Walk Through Windows of Current Application (Reverse)'
set_shortcut 'kwin' 'Window Maximize' 'Meta+Up' 'Meta+PgUp' 'Maximize Window'
set_shortcut 'kwin' 'Window Minimize' 'Alt+F9' 'Meta+PgDown' 'Minimize Window'
set_shortcut 'kwin' 'Window One Screen Down' 'Meta+Ctrl+Alt+Shift+J\tMeta+Ctrl+Alt+Shift+Down' 'none' 'Move Window One Screen Down'
set_shortcut 'kwin' 'Window One Screen Up' 'Meta+Ctrl+Alt+Shift+K\tMeta+Ctrl+Alt+Shift+Up' 'none' 'Move Window One Screen Up'
set_shortcut 'kwin' 'Window One Screen to the Left' 'Meta+Ctrl+Alt+Shift+H\tMeta+Ctrl+Alt+Shift+Left' 'none' 'Move Window One Screen to the Left'
set_shortcut 'kwin' 'Window One Screen to the Right' 'Meta+Ctrl+Alt+Shift+L\tMeta+Ctrl+Alt+Shift+Right' 'none' 'Move Window One Screen to the Right'
set_shortcut 'kwin' 'Window Quick Tile Bottom' 'none' 'Meta+Down' 'Quick Tile Window to the Bottom'
set_shortcut 'kwin' 'Window Quick Tile Top' 'none' 'Meta+Up' 'Quick Tile Window to the Top'
set_shortcut 'kwin' 'Window Resize' 'Meta+Z' 'none' 'Resize Window'
set_shortcut 'kwin' 'Window to Desktop 1' 'Ctrl+Shift+F1\tCtrl+Shift+F9' 'none' 'Window to Desktop 1'
set_shortcut 'kwin' 'Window to Desktop 2' 'Ctrl+Shift+F2\tCtrl+Shift+F10' 'none' 'Window to Desktop 2'
set_shortcut 'kwin' 'Window to Desktop 3' 'Ctrl+Shift+F3\tCtrl+Shift+F11' 'none' 'Window to Desktop 3'
set_shortcut 'kwin' 'Window to Desktop 4' 'Ctrl+Shift+F4\tCtrl+Shift+F12' 'none' 'Window to Desktop 4'
set_shortcut 'kwin' 'Window to Next Desktop' 'Meta+Shift+PgDown' 'none' 'Window to Next Desktop'
set_shortcut 'kwin' 'Window to Previous Desktop' 'Meta+Shift+PgUp' 'none' 'Window to Previous Desktop'

set_shortcut 'plasmashell' 'activate task manager entry 1' 'Meta+1\tMeta+N' 'Meta+1' 'Activate Task Manager Entry 1'
set_shortcut 'plasmashell' 'activate task manager entry 2' 'Meta+2\tMeta+E' 'Meta+2' 'Activate Task Manager Entry 2'
set_shortcut 'plasmashell' 'activate task manager entry 3' 'Meta+3\tMeta+I' 'Meta+3' 'Activate Task Manager Entry 3'
set_shortcut 'plasmashell' 'activate task manager entry 4' 'Meta+4\tMeta+O' 'Meta+4' 'Activate Task Manager Entry 4'
set_shortcut 'plasmashell' 'activate task manager entry 5' 'Meta+5\tMeta+J' 'Meta+5' 'Activate Task Manager Entry 5'
set_shortcut 'plasmashell' 'activate task manager entry 6' 'Meta+6\tMeta+L' 'Meta+6' 'Activate Task Manager Entry 6'
set_shortcut 'plasmashell' 'activate task manager entry 7' 'Meta+7\tMeta+U' 'Meta+7' 'Activate Task Manager Entry 7'
set_shortcut 'plasmashell' 'activate task manager entry 8' 'Meta+8\tMeta+Y' 'Meta+8' 'Activate Task Manager Entry 8'
set_shortcut 'plasmashell' 'activate task manager entry 9' 'Meta+9\tMeta+;' 'Meta+9' 'Activate Task Manager Entry 9'
set_shortcut 'plasmashell' 'clipboard_action' 'Meta+Ctrl+X' 'none' 'Toggle Automatic Popping Up of Action Menu'
set_shortcut 'plasmashell' 'next activity' 'Meta+A' 'none' 'Walk through activities'
set_shortcut 'plasmashell' 'previous activity' 'Meta+Shift+A' 'none' 'Walk through activities (Reverse)'
set_shortcut 'plasmashell' 'show dashboard' 'none' 'Ctrl+F12' 'Show Desktop'

set_launcher 'com.mitchellh.ghostty.desktop' 'none'
set_launcher 'net.local.1password.desktop' 'Ctrl+Shift+Space'
set_launcher 'org.kde.dolphin.desktop' 'none'
set_launcher 'org.kde.konsole.desktop' 'none'
set_launcher 'org.kde.krunner.desktop' 'Search\tAlt+F2\tMeta+Space'

if [ "$changed" -eq 0 ]; then
    log INFO "KDE shortcuts are already up to date"
else
    log WARNING "Wrote ${changed} KDE shortcuts. Log in again to load them, then rerun this: KWin may overwrite the file before the session ends"
fi
