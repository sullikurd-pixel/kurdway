#!/usr/bin/env bash

set -euo pipefail

NAME="kurdway-brouter"

IMAGE="ghcr.io/abrensch/brouter@sha256:8c6e3f6d187b125e8ee6eea4d60d6ab3e26f722ec352aa03aca1479fa0b52f99"

DATA="$HOME/.kurdway-routing/segments4"

URL="http://127.0.0.1:17777/brouter?lonlats=44.0092,36.1911%7C44.0150,36.1950&profile=hiking-mountain&alternativeidx=0&format=geojson"

health(){
    curl -fsS --max-time 15 "$URL" |
    python3 -c '
import json,sys
d=json.load(sys.stdin)
assert any(
    f.get("geometry",{}).get("type")=="LineString"
    for f in d.get("features",[])
)
'
}

echo "===== VERIFY ROUTING DATA ====="

test -d "$DATA"

COUNT=$(find "$DATA" -maxdepth 1 -type f \
    -name '*.rd5' -size +0c | wc -l)

echo "RD5 FILES: $COUNT"

test "$COUNT" -ge 8

docker info >/dev/null

if health 2>/dev/null; then
    echo "BROUTER ALREADY HEALTHY"
    exit 0
fi

if docker inspect "$NAME" >/dev/null 2>&1; then

    if [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = "true" ]; then
        echo "Container running but unhealthy."
        docker logs --tail 30 "$NAME"
        exit 1
    fi

    if docker start "$NAME"; then

        for i in $(seq 1 15); do
            if health 2>/dev/null; then
                echo "BROUTER RESTARTED"
                exit 0
            fi
            sleep 2
        done

        echo "Container started but health check failed."
        exit 1
    fi

    BACKUP="$HOME/KURDWAY-backups/BROUTER-$(date +%Y%m%d-%H%M%S)"

    mkdir -p "$BACKUP"
    chmod 700 "$BACKUP"

    docker inspect "$NAME" > "$BACKUP/container.json"

    BROKEN="${NAME}-broken-$(date +%Y%m%d-%H%M%S)"

    docker rename "$NAME" "$BROKEN"

    echo "OLD CONTAINER PRESERVED: $BROKEN"

fi

echo "===== REBUILD CONTAINER ====="

docker image inspect "$IMAGE" >/dev/null 2>&1 ||
docker pull "$IMAGE"

docker run -d \
    --name "$NAME" \
    --restart unless-stopped \
    -p 127.0.0.1:17777:17777 \
    -e MAXTHREADS=2 \
    -v "$DATA:/segments4:ro" \
    "$IMAGE"

echo "===== ROUTING HEALTH CHECK ====="

for i in $(seq 1 30); do

    if health 2>/dev/null; then

        echo "BROUTER RECOVERY: PASS"
        exit 0

    fi

    sleep 2

done

docker logs --tail 50 "$NAME"

echo "BROUTER RECOVERY: FAIL"

exit 1
