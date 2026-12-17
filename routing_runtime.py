"""One private, sequential BRouter worker. Never imported by the API."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets
import select
import signal
import socket
import stat
import subprocess
import time

from governance.quality_gate import Budget, MIB
from routing_channel import (DIRECTORY, SOCKET, LIMIT, canonical, exchange, identity,
                             peer, policy, receive, require, require_private_host, send)

IMAGE = "ghcr.io/abrensch/brouter@sha256:8c6e3f6d187b125e8ee6eea4d60d6ab3e26f722ec352aa03aca1479fa0b52f99"
BASE = Path.home() / ".kurdway-routing"
SEGMENTS = BASE / "segments4"
FIXTURE = (b"lonlats=44.0092%2C36.1911%7C44.015%2C36.195"
           b"&profile=hiking-mountain&alternativeidx=0&format=geojson")
RETRIES = (2, 8, 30)
# Length-prefixed ASCII frames with an independent nonce for each exchange.
# Only Bash builtins handle the body. No interpolation into child argv or files.
BRIDGE = r"""
set -eu
export LC_ALL=C
ulimit -c 0
test "$EUID" -ne 0
/app/server.sh </dev/null >/dev/null 2>&1 &
pid=$!
for i in {1..35}; do
    kill -0 "$pid"
    grep -qi ':4571 ' /proc/net/tcp* && break
    sleep 1
done
while IFS= read -r -N 40 hdr; do
    [[ "$hdr" =~ ^[0-9a-f]{32}[0-9]{8}$ ]]
    n=$((10#${hdr:32}))
    (( n > 0 && n <= 8192 ))
    IFS= read -r -N "$n" params
    [[ "$params" =~ ^lonlats=[0-9A-Fa-f%+.-]+\&profile=(hiking-mountain|trekking|mtb)\&alternativeidx=0\&format=geojson$ ]]
    exec 3<>/dev/tcp/127.0.0.1/17777
    printf 'POST /brouter HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/x-www-form-urlencoded\r\nCache-Control: no-store\r\nContent-Length: %s\r\nConnection: close\r\n\r\n%s' "$n" "$params" >&3
    unset params
    IFS= read -r -t 18 line <&3
    [[ "$line" == "HTTP/1.1 200 "* ]]
    while IFS= read -r -t 2 line <&3; do
        [[ "$line" == $'\r' ]] && break
    done
    code=0
    IFS= read -r -t 18 -d '' -n 8388609 body <&3 || code=$?
    exec 3>&-
    [[ "$code" == 1 && -n "$body" ]]
    printf '%s%08d%s' "${hdr:0:32}" "${#body}" "$body"
    unset body
done
"""


def docker_command(host, segments):
    return ["/usr/bin/docker", "--host=unix://" + str(host), "run",
            "--pull=never", "--rm", "-i", "--network", "none", "--log-driver", "none",
            "--read-only", "--user", "brouter", "--cap-drop", "ALL",
            "--security-opt=no-new-privileges", "--ulimit", "core=0:0",
            "--memory", "768m", "--memory-swap", "768m", "--cpus", "1", "--pids-limit", "80",
            "--tmpfs", "/run/kw:size=16m,noexec,nosuid,nodev,mode=1777",
            "--mount", f"type=bind,src={segments},dst=/segments4,readonly",
            "-e", "MAXTHREADS=1", "-e",
            "JAVA_OPTS=-Djava.io.tmpdir=/run/kw -XX:-UsePerfData -Xmx384M -DmaxRunningTime=15 -DusePOSTRequests=true",
            "--entrypoint", "/bin/bash", IMAGE, "-c", BRIDGE]


def verify_segments(folder, manifest):
    require(folder.resolve() == folder and len(manifest) == 8 and "," not in str(folder))
    require(set(p.name for p in folder.iterdir()) == set(manifest))
    for name, expected in manifest.items():
        path = folder / name
        require(path.suffix == ".rd5" and stat.S_ISREG(path.lstat().st_mode))
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha256").hexdigest() == expected)


class Guard(Budget):
    def __init__(self, storage, expires):
        self.expires = expires
        require(storage.is_absolute() and storage.is_dir())
        super().__init__()
        for path in (storage, SEGMENTS, DIRECTORY):
            self.volumes[path.stat().st_dev] = path
        self.initial = self.space()
        require(min(self.initial) >= (2048+576)*MIB)
        self.sample(start=True)

    def sample(self, start=False):
        super().sample()
        require(time.time() < self.expires)
        available = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])*1024
        root = Path("/sys/fs/cgroup")
        cg = Path("/proc/self/cgroup").read_text().strip()
        require(cg.startswith("0::/"))
        group = root / cg[4:]
        require(group.resolve().is_relative_to(root))
        while True:
            if (group/"memory.max").is_file():
                limit = (group/"memory.max").read_text().strip()
                if limit != "max":
                    available = min(available, int(limit) - int((group/"memory.current").read_text()))
            else:
                require(group == root and (root/"cgroup.controllers").is_file())
            if group == root:
                break
            group = group.parent
        require(available >= (1920 if start else 1024)*MIB)
        require(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss < 128*1024)


def preflight():
    conf = policy()
    identity(conf, "worker_uid")
    host = Path(f"/run/user/{os.getuid()}/docker.sock")
    require(host.resolve() == host and stat.S_ISSOCK(host.lstat().st_mode)
            and host.stat().st_uid == os.getuid())
    command = docker_command(host, SEGMENTS)

    def inspect(*args):
        return json.loads(subprocess.check_output(command[:2] + list(args), timeout=6,
                          env={"HOME": str(Path.home())}, stderr=subprocess.DEVNULL))

    info = inspect("info", "--format", "{{json .}}")
    require("name=rootless" in info["SecurityOptions"] and str(info["CgroupVersion"]) == "2"
            and info["MemoryLimit"] and info["CpuCfsQuota"] and info["PidsLimit"]
            and info["SwapLimit"])
    require(IMAGE in inspect("image", "inspect", IMAGE, "--format", "{{json .RepoDigests}}"))
    guard = Guard(Path(info["DockerRootDir"]), conf["expires"])
    verify_segments(SEGMENTS, conf["segments"])
    return conf, guard, command


def read_pipe(fd, count, deadline, sample):
    data = bytearray()
    while len(data) < count:
        sample()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        if select.select([fd], [], [], min(0.5, remaining))[0]:
            chunk = os.read(fd, min(65536, count-len(data)))
            if not chunk:
                raise BrokenPipeError
            data.extend(chunk)
    return bytes(data)


class Worker:
    def __init__(self, command, guard):
        self.guard = guard
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, env={"HOME": str(Path.home())},
                                        bufsize=0, start_new_session=True)

    def route(self, body):
        payload = canonical(body)
        nonce = secrets.token_hex(16).encode()
        frame = nonce + b"%08d" % len(payload) + payload
        require(len(frame) <= 4096)
        deadline = time.monotonic() + 24
        fd = self.process.stdout.fileno()
        if self.process.poll() is not None or not select.select([], [self.process.stdin], [], 1)[1]:
            raise BrokenPipeError
        if self.process.stdin.write(frame) != len(frame):
            raise BrokenPipeError
        header = read_pipe(fd, 40, deadline, self.guard.sample)
        if header[:32] != nonce or not header[32:].isdigit() or not 0 < int(header[32:]) <= LIMIT:
            raise ValueError("Invalid response frame")
        raw = read_pipe(fd, int(header[32:]), deadline, self.guard.sample)
        result = json.loads(raw)
        if (not isinstance(result, dict) or result.get("type") != "FeatureCollection"
                or not isinstance(result.get("features"), list) or not result["features"]):
            raise ValueError("Invalid route")
        return raw

    def close(self):
        self.process.stdin.close()
        self.process.stdout.close()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
            raise RuntimeError("Worker shutdown unconfirmed")


def health(worker):
    from routing import Plan, normalize_brouter
    plan = Plan(points=[{"lon":44.0092,"lat":36.1911},{"lon":44.015,"lat":36.195}])
    result = normalize_brouter(json.loads(worker.route(FIXTURE)), plan)
    if result["distance_m"] <= 0 or result["duration_s"] <= 0:
        raise ValueError("Invalid probe")


class Lifecycle:
    def __init__(self, factory, clock=time.monotonic):
        self.factory = factory
        self.clock = clock
        self.worker = None
        self.failures = 0
        self.next_check = 0
        self.idle_until = clock() + 900
        self.stopped = False
        self.exhausted = False

    def stop(self):
        self.stopped = True
        if self.worker:
            old, self.worker = self.worker, None
            old.close()

    def failed(self):
        if self.worker:
            old, self.worker = self.worker, None
            old.close()
        if self.failures == len(RETRIES):
            self.exhausted = True
            self.stop()
            return
        self.next_check = self.clock() + RETRIES[self.failures]
        self.failures += 1

    def tick(self):
        if self.stopped or self.clock() >= self.idle_until:
            self.stop()
        elif self.clock() >= self.next_check:
            try:
                if not self.worker:
                    self.worker = self.factory()
                health(self.worker)
                self.next_check = self.clock() + 60
            except PermissionError:
                raise
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
                self.failed()

    def plan(self, data):
        if self.stopped or self.worker is None or self.clock() >= self.idle_until:
            raise ConnectionError
        canonical(data)
        try:
            response = self.worker.route(data)
        except PermissionError as exc:
            raise RuntimeError("Worker guard refused") from exc
        except (OSError, ValueError):
            self.failed()
            raise
        self.idle_until = self.clock() + 900
        return response


def handle(sock, state, conf):
    uid = peer(sock)
    require(uid in (conf["worker_uid"], conf["api_uid"]))
    start = time.monotonic()
    data = receive(sock, 8192, start + 2)
    if uid == conf["worker_uid"]:
        require(data in (b"stop", b"status"))
        if data == b"stop":
            state.stop()
        response = b"ready" if state.worker else b"unavailable"
    else:
        response = state.plan(data)
    send(sock, response, start + 25)


def serve():
    conf, guard, command = preflight()

    def create():
        guard.sample(start=True)
        require_private_host()
        require(policy() == conf)
        verify_segments(SEGMENTS, conf["segments"])
        return Worker(command, guard)

    state = Lifecycle(create)
    with socket.socket(socket.AF_UNIX) as listener:
        lock = os.open(DIRECTORY, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Never replace an existing endpoint. Stale sockets need owner review.
            previous = os.umask(0o117)  # kernel creates the socket as 0660, never world-accessible
            try:
                listener.bind(str(SOCKET))
            finally:
                os.umask(previous)
            try:
                os.chown(SOCKET, -1, conf["shared_gid"])
                require(stat.S_IMODE(SOCKET.lstat().st_mode) == 0o660)
                listener.listen(1)
                listener.settimeout(0.5)
                while not state.stopped:
                    guard.sample()
                    require(policy() == conf)
                    if state.clock() >= state.next_check:
                        require_private_host()
                    state.tick()
                    if state.stopped:
                        break
                    try:
                        connection, _ = listener.accept()
                    except TimeoutError:
                        continue
                    with connection:
                        try:
                            handle(connection, state, conf)
                        except (OSError, ValueError):
                            guard.sample()
            finally:
                listener.close()
                SOCKET.unlink(missing_ok=True)
                state.stop()
        finally:
            os.close(lock)
    if state.exhausted:
        raise RuntimeError("Recovery limit")


def operation(action):
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if action in ("start", "engine-start", "auto"):
            if action == "auto" and policy().get("autostart") is not True:
                return
            os.umask(0o077)
            signal.signal(signal.SIGTERM, lambda *_: exit_signal())
            serve()
        elif action == "api-check":
            identity(policy(), "api_uid")
        elif action == "preflight":
            preflight()
            print("Private routing preflight passed")
        else:
            reply = exchange(b"stop" if action == "stop" else b"status", control=True)
            require(reply in (b"ready", b"unavailable"))
            print(reply.decode("ascii"))
            if action != "stop" and reply != b"ready":
                raise SystemExit(1)
    except Exception:
        raise SystemExit("Private routing unavailable. Check provisioned policy, identities, rootless daemon, segments and limits.") from None


def exit_signal():
    raise SystemExit(0)
