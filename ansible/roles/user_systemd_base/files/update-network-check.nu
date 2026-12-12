#!/usr/bin/env nu
def log [message: string] {
    print --stderr $message
}

def nmcli-complete [args: list<string>] {
    ^nmcli ...$args | complete
}

def get-active-connections [] {
    let result = (
        nmcli-complete [
            "--terse"
            "--fields" "UUID,TYPE,DEVICE,NAME"
            "connection"
            "show"
            "--active"
        ]
    )

    if $result.exit_code != 0 {
        return []
    }

    $result.stdout
    | lines
    | where ($it | is-not-empty)
    | each {|line|
        let parts = ($line | split row ":")
        {
            UUID: ($parts | get 0? | default "")
            TYPE: ($parts | get 1? | default "")
            DEVICE: ($parts | get 2? | default "")
            NAME: ($parts | skip 3 | str join ":")
        }
    }
    | where {|connection| $connection.TYPE in [
        "802-3-ethernet"
        "802-11-wireless"
        "bluetooth"
    ]}
}

def get-connection-name [connection: record] {
    let name = ($connection | get NAME)
    if ($name | is-empty) {
        return ($connection | get UUID)
    }

    return $name
}

def get-configured-metered [connection_uuid: string] {
    let result = (
        nmcli-complete [
            "--get-values"
            "connection.metered"
            "connection"
            "show"
            $connection_uuid
        ]
    )

    if $result.exit_code != 0 {
        return "unknown"
    }

    $result.stdout
    | lines
    | get 0?
    | default "unknown"
    | str trim
}

def get-runtime-metered [device_name: string] {
    let result = (
        nmcli-complete [
            "--get-values"
            "GENERAL.METERED"
            "device"
            "show"
            $device_name
        ]
    )

    if $result.exit_code != 0 {
        return "unknown"
    }

    $result.stdout
    | lines
    | get 0?
    | default "unknown"
    | str trim
}

def is-metered [connection_uuid: string, device_name: string] {
    let configured_metered = (get-configured-metered $connection_uuid)
    if $configured_metered == "yes" {
        return true
    }

    if $configured_metered == "no" {
        return false
    }

    let runtime_metered = (get-runtime-metered $device_name)
    $runtime_metered | str starts-with "yes"
}

def main [] {
    if (which nmcli | length) == 0 {
        log "INFO: nmcli is unavailable; skipping metered-network check."
        return
    }

    if (nmcli-complete ["general" "status"]).exit_code != 0 {
        log "INFO: NetworkManager is unavailable; skipping metered-network check."
        return
    }

    let connections = (get-active-connections)

    if ($connections | is-empty) {
        log "INFO: No active ethernet, wifi, or bluetooth NetworkManager connections."
        exit 1
    }

    for connection in $connections {
        let connection_uuid = ($connection | get UUID)
        let device_name = ($connection | get DEVICE)
        let connection_type = ($connection | get TYPE)
        let name = (get-connection-name $connection)

        if $connection_type == "bluetooth" {
            log $"INFO: Bluetooth tethering network is connected. Connection: ($name)"
            exit 1
        }

        if (is-metered $connection_uuid $device_name) {
            log $"INFO: Metered network is connected. Connection: ($name)"
            exit 1
        }
    }
}
