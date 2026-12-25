#!/bin/sh
set -eu

# Pick up renewed TLS certificates every 6 hours without restarting nginx.
(
    while :; do
        sleep 21600
        nginx -s reload || echo "40-reload.sh: nginx reload failed" >&2
    done
) </dev/null &
