#!/bin/sh

# Managed by Ansible.

set -eu

usage() {
    printf '%s\n' "usage: check-internet.sh --url=URL [--timeout-seconds=SECONDS] [--interval-seconds=SECONDS]" >&2
}

validate_positive_integer() {
    case "$2" in
    '' | *[!0-9]*)
        printf '%s must be a positive integer: %s\n' "$1" "$2" >&2
        exit 255
        ;;
    *)
        if [ "$2" -le 0 ]; then
            printf '%s must be greater than zero: %s\n' "$1" "$2" >&2
            exit 255
        fi
        ;;
    esac
}

parse_args() {
    check_url=''
    timeout_seconds=900
    interval_seconds=180

    while [ "$#" -gt 0 ]; do
        case "$1" in
        --help)
            usage
            exit 0
            ;;
        --url=*)
            check_url=${1#--url=}
            ;;
        --timeout-seconds=*)
            timeout_seconds=${1#--timeout-seconds=}
            ;;
        --interval-seconds=*)
            interval_seconds=${1#--interval-seconds=}
            ;;
        *)
            printf 'unknown argument: %s\n' "$1" >&2
            exit 255
            ;;
        esac
        shift
    done

    if [ "$check_url" = "" ]; then
        usage
        exit 255
    fi

    validate_positive_integer timeout_seconds "$timeout_seconds"
    validate_positive_integer interval_seconds "$interval_seconds"
}

wait_for_internet() {
    curl_timeout_seconds=10
    deadline_seconds=$(($(date +%s) + timeout_seconds))

    while :; do
        now_seconds=$(date +%s)
        remaining_seconds=$((deadline_seconds - now_seconds))
        if [ "$remaining_seconds" -le 0 ]; then
            return 1
        fi

        request_timeout_seconds=$curl_timeout_seconds
        if [ "$request_timeout_seconds" -gt "$remaining_seconds" ]; then
            request_timeout_seconds=$remaining_seconds
        fi

        if curl \
            --silent \
            --show-error \
            --fail \
            --location \
            --output /dev/null \
            --connect-timeout 5 \
            --max-time "$request_timeout_seconds" \
            "$check_url"; then
            return 0
        fi

        now_seconds=$(date +%s)
        remaining_seconds=$((deadline_seconds - now_seconds))
        if [ "$remaining_seconds" -le 0 ]; then
            return 1
        fi

        sleep_seconds=$interval_seconds
        if [ "$sleep_seconds" -gt "$remaining_seconds" ]; then
            sleep_seconds=$remaining_seconds
        fi

        sleep "$sleep_seconds"
    done
}

main() {
    parse_args "$@"

    if ! command -v curl >/dev/null 2>&1; then
        printf '%s\n' 'curl is required' >&2
        exit 255
    fi

    if wait_for_internet; then
        exit 0
    fi

    # ExecCondition treats exit codes 1..254 as a skipped start instead of a failure.
    exit 1
}

main "$@"
