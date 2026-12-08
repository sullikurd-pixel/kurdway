#!/usr/bin/env bash

set -e

cd "$(dirname "$0")"

mkdir -p "$HOME/KURDWAY-logs"

echo "===== STARTING KURDWAY ====="

if ! docker inspect -f '{{.State.Running}}' \
kurdway-brouter 2>/dev/null | grep -qx true; then

    docker start kurdway-brouter

fi

echo "===== CHECK ROUTING ENGINE ====="

READY=0

for i in $(seq 1 20); do

    if curl -fsS --max-time 10 \
    "http://127.0.0.1:17777/brouter?lonlats=44.0092,36.1911%7C44.0150,36.1950&profile=hiking-mountain&alternativeidx=0&format=geojson" \
    | .venv/bin/python -c '
import json,sys
data=json.load(sys.stdin)
assert any(
    f.get("geometry",{}).get("type")=="LineString"
    and len(f["geometry"].get("coordinates",[]))>=2
    for f in data.get("features",[])
)
' 2>/dev/null; then

        READY=1
        break

    fi

    sleep 2

done

test "$READY" = 1

echo "BROUTER: ONLINE"

if ! ss -ltn | grep -q ':8782 '; then

    KURDWAY_BROUTER_ENABLED=1 nohup \
    .venv/bin/python platform_preview.py \
    > "$HOME/KURDWAY-logs/navigation.log" 2>&1 \
    < /dev/null &

fi

if ! ss -ltn | grep -q ':8793 '; then

    KURDWAY_BROUTER_ENABLED=1 nohup \
    .venv/bin/python -m uvicorn server:app \
    --host 127.0.0.1 --port 8793 \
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
