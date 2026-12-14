"""Opt-in pytest lab. No Docker access in the API or in ordinary regression."""
import io
from governance.quality_gate import Budget, execute

from KURDWAY_ROUTING_BUILD import BASE, IMAGE
from test_api_v1 import ROUTES, client

# Only this namespace can address the engine. No host port or external network.
# Pass the encoded POST body on stdin, never through argv, environment or logs.
BRIDGE = r"""
set -eu
/app/server.sh >/dev/null 2>&1 &
for i in {1..35}; do
    grep -qi ":4571 " /proc/net/tcp* && break
    sleep 1
done
params=$(cat)
exec 3<>/dev/tcp/127.0.0.1/17777
printf 'POST /brouter HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/x-www-form-urlencoded\r\nCache-Control: no-store\r\nContent-Length: %s\r\nConnection: close\r\n\r\n%s' "${#params}" "$params" >&3
timeout 20 head -c 1000000 <&3
"""


class IsolatedEngine:
    def open(self, request, timeout):
        expected = (b"lonlats=44.0092%2C36.1911%7C44.015%2C36.195"
                    b"&profile=hiking-mountain&alternativeidx=0&format=geojson")
        if (request.full_url != "http://127.0.0.1:17777/brouter"
                or request.get_method() != "POST" or request.data != expected):
            raise RuntimeError("Only the fixed public fixture is permitted")
        segments = BASE / "segments4"
        if (segments.is_symlink() or BASE.is_symlink()
                or not (segments / "E40_N35.rd5").is_file()):
            raise RuntimeError("Missing or unsafe segment mount")
        command = [
            "/usr/bin/docker", "--host=unix:///var/run/docker.sock", "run",
            "--pull=never", "--rm", "-i", "--network", "none", "--log-driver", "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt=no-new-privileges",
            "--memory", "768m", "--cpus", "1", "--pids-limit", "80",
            "--tmpfs", "/run/kw:size=16m,noexec,nosuid,nodev", "--mount", f"type=bind,src={segments},dst=/segments4,readonly",
            "-e", "MAXTHREADS=1", "-e", "JAVA_OPTS=-Djava.io.tmpdir=/run/kw -XX:-UsePerfData -Xmx384M -DmaxRunningTime=15 -DusePOSTRequests=true",
            "--entrypoint", "/bin/bash", IMAGE, "-c", BRIDGE,
        ]
        raw = execute(command, 85, Budget(), request.data)
        headers, body = raw.split(b"\r\n\r\n", 1)
        if not headers.startswith(b"HTTP/1.1 200 "):
            raise RuntimeError("Engine POST rejected")
        response = io.BytesIO(body)
        response.status = 200
        return response


def test_private_post(client, monkeypatch):
    monkeypatch.setenv("KURDWAY_BROUTER_ENABLED", "1")
    monkeypatch.setattr("routing.build_opener", lambda *args: IsolatedEngine())
    for url in ROUTES:
        response = client.post(url, json={"points": [
            {"lat": 36.1911, "lon": 44.0092}, {"lat": 36.195, "lon": 44.015}]})
        if response.status_code != 200 or "no-store" not in response.headers["cache-control"]:
            raise AssertionError("Private plan unavailable")
        route = response.json()
        if (route["navigation_allowed"] is not False or route["distance_m"] <= 0
                or route["verification"] != "unverified"):
            raise AssertionError("Invalid mapped route or unsafe navigation authority")
