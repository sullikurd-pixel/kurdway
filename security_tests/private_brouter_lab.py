"""Opt-in lab. Two authenticated API versions, one isolated fixture-only worker."""
import json
from pathlib import Path
import secrets
import statistics
import time

from governance.quality_gate import Budget, execute
from routing_runtime import FIXTURE, SEGMENTS, Worker, docker_command, health
from test_api_v1 import ROUTES, client


def test_private_post(client, monkeypatch):
    if (SEGMENTS.resolve() != SEGMENTS or not (SEGMENTS/"E40_N35.rd5").is_file()):
        raise RuntimeError("Missing or unsafe segment mount")
    guard = Budget()
    if guard.minimum < 2624 * 1024**2:
        raise RuntimeError("Storage guard")
    command = docker_command(Path("/var/run/docker.sock"), SEGMENTS)
    cold = []
    # Sequential restarts. Measure startup separately from the warm plan path.
    for _ in range(3):
        name = "kw-lab-" + secrets.token_hex(12)
        guard.sample()
        start = time.monotonic()
        worker = Worker(command[:3]+["--name", name]+command[3:], guard)
        try:
            health(worker)
            cold.append((time.monotonic()-start)*1000)
        finally:
            if len(cold) != 3:
                worker.close()
    try:
        inspection = json.loads(execute(command[:2] + [
            "inspect", "--format", "{{json .HostConfig}}", name], 8, guard))
        if (inspection["NetworkMode"] != "none" or inspection["PortBindings"]
                or inspection["LogConfig"]["Type"] != "none" or not inspection["ReadonlyRootfs"]
                or inspection["Privileged"] or inspection["Memory"] != 768*1024**2):
            raise AssertionError("Container isolation failed")

        def fixed(data):
            if data != FIXTURE:
                raise RuntimeError("Only the public QA fixture is permitted")
            return worker.route(data)

        monkeypatch.setenv("KURDWAY_BROUTER_ENABLED", "1")
        monkeypatch.setattr("routing_channel.exchange", fixed)
        samples = []
        for url in ROUTES * 5:
            start = time.monotonic()
            response = client.post(url, json={"points": [
                {"lat": 36.1911, "lon": 44.0092}, {"lat": 36.195, "lon": 44.015}]})
            samples.append((time.monotonic()-start)*1000)
            if response.status_code != 200 or "no-store" not in response.headers["cache-control"]:
                raise AssertionError("Private plan unavailable")
            route = response.json()
            if (route["navigation_allowed"] is not False or route["distance_m"] <= 0
                    or route["verification"] != "unverified"):
                raise AssertionError("Invalid mapped route or unsafe navigation authority")
        # Only aggregate memory values cross this diagnostic boundary.
        stats = execute(command[:2] + ["exec", name, "/bin/bash", "-c", """
            set -eu
            [[ ! -S /var/run/docker.sock && ! -e /sys/class/net/eth0 ]]
            for task in /proc/[0-9]*; do
                if [[ $(cat "$task/comm") == java ]]; then
                    while read -r field value units; do
                        if [[ "$field" == VmHWM: ]]; then echo "$value"; fi
                    done < "$task/status"
                fi
            done
        """], 8, guard)
        rss = int(stats)
        if not 0 < rss < 768*1024:
            raise AssertionError("Invalid Java RSS")
        print(json.dumps({"cold_p95_ms":round(statistics.quantiles(cold, n=100, method="inclusive")[94],2),
            "warm_p95_ms":round(statistics.quantiles(samples, n=100, method="inclusive")[94],2),
            "java_high_water_kib":rss,"peak_growth":guard.peak}))
    finally:
        worker.close()
