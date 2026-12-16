#!/usr/bin/env bash

set -e

cd "$(dirname "$0")"

ulimit -c 0
if [ "${1:-}" = "--private-supervisor" ]; then
    exec .venv/bin/python KURDWAY_ROUTING_BUILD.py auto
fi

mkdir -p "$HOME/KURDWAY-logs"

echo "===== STARTING KURDWAY ====="

# The separately provisioned supervisor runs "auto" under its own UID.
# Never give the web account container lifecycle authority.
if [ "${KURDWAY_PRIVATE_PLANNER:-0}" = 1 ]; then
    .venv/bin/python KURDWAY_ROUTING_BUILD.py api-check
    export KURDWAY_BROUTER_ENABLED=1
else
    export KURDWAY_BROUTER_ENABLED=0
fi
export KURDWAY_VALHALLA_ENABLED=0

if ! ss -ltn | grep -q ':8782 '; then

    nohup \
    .venv/bin/python platform_preview.py \
    > "$HOME/KURDWAY-logs/navigation.log" 2>&1 \
    < /dev/null &

fi

if ! ss -ltn | grep -q ':8793 '; then

    nohup \
    .venv/bin/python -m uvicorn server:app \
    --host 127.0.0.1 --port 8793 --no-access-log --no-proxy-headers \
    > "$HOME/KURDWAY-logs/development.log" 2>&1 \
    < /dev/null &

fi

if ! pgrep -f '[s]earch_maintenance.py --watch' >/dev/null; then

    nohup .venv/bin/python -u \
    search_maintenance.py --watch \
    > "$HOME/KURDWAY-logs/search-maintenance.log" 2>&1 \
    < /dev/null &

fi

for PORT in 8782 8793; do

    READY=0

    for i in $(seq 1 30); do

        if curl -fsS --max-time 3 \
        "http://127.0.0.1:$PORT/" \
        -o /dev/null 2>/dev/null; then

            READY=1
            break

        fi

        sleep 1

    done

    test "$READY" = 1

    echo "SERVER $PORT: ONLINE"

done

echo "===== SMART MOUNTAIN CHECK ====="

curl -fsS --max-time 20 \
"http://127.0.0.1:8782/api/trails/status?region=iq&mountain_osm_id=2486439408" \
| .venv/bin/python -c '
import json,sys
d=json.load(sys.stdin)
assert d["mountain_coverage"]["status"]=="available"
assert d["navigation_allowed"] is False
print("SMART MOUNTAIN: ONLINE")
'

pgrep -af '[s]earch_maintenance.py --watch'

echo "===== KURDWAY READY ====="

echo "https://${CODESPACE_NAME}-8782.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}/"
