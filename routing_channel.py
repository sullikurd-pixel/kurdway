"""Private plan channel. This module has no Docker or process control access."""
import grp
import io
import json
import os
from pathlib import Path
import resource
import socket
import stat
import struct
import time
from urllib.parse import parse_qs, urlencode

DIRECTORY = Path("/run/kurdway")
SOCKET = DIRECTORY / "planner.sock"
POLICY = Path("/etc/kurdway/routing.json")
LIMIT = 8 * 1024**2
PROFILES = {"walking": "hiking-mountain", "hiking": "hiking-mountain",
            "cycling": "trekking", "mtb": "mtb", "running": "hiking-mountain"}
ENDPOINT = "http://127.0.0.1:17777/brouter"


def require(condition):
    if not condition:
        raise PermissionError("Private routing unavailable")


LEGACY_PORT = 17777


def require_clear_port(proc_net=Path("/proc/net")):
    """Check local socket metadata only. Never connect to the legacy service."""
    for table in ("tcp", "tcp6", "udp", "udp6"):
        with (proc_net / table).open("rb") as stream:
            require(stream.readline().split()[:2] == [b"sl", b"local_address"])
            for row in stream:
                fields = row.split()
                require(len(fields) >= 4)
                address, separator, port = fields[1].partition(b":")
                require(bool(address) and separator and len(port) == 4)
                require(int(port, 16) != LEGACY_PORT)


def require_private_host():
    # A container's network namespace cannot establish the host's forwarding state.
    require(not any(os.environ.get(key) for key in ("CODESPACES", "CODESPACE_NAME")))
    require(not Path("/workspaces/.codespaces/shared").exists())
    require_clear_port()


def policy():
    for path in (POLICY.parent, POLICY):
        info = path.lstat()
        require(path.resolve() == path and info.st_uid == 0 and not info.st_mode & 0o022)
    require(stat.S_ISREG(info.st_mode) and info.st_size <= 16384)
    return validate_policy(json.loads(POLICY.read_bytes()))


def validate_policy(config):
    for key in ("api_uid", "worker_uid", "shared_gid", "expires"):
        require(type(config[key]) is int and config[key] > 0)
    require(type(config["monthly_nok"]) is int and 0 <= config["monthly_nok"] <= 100)
    require(config["api_uid"] != config["worker_uid"] and config["expires"] > time.time()
            and config["prepaid"] is True and config["development"] is True)
    return config


def identity(conf, role):
    require_private_host()
    require(os.getuid() == os.geteuid() == conf[role] and os.getuid() != 0)
    require(not os.access("/var/run/docker.sock", os.W_OK))
    require(os.environ.get("DOCKER_HOST") is None)
    groups = {os.getegid(), *os.getgroups()}
    require(conf["shared_gid"] in groups and 0 not in groups)
    require(not any(g.gr_name in {"docker", "sudo", "wheel"} and g.gr_gid in groups
                    for g in grp.getgrall()))
    require(not any(line.startswith("CapEff:") and int(line.split()[1], 16)
                    for line in Path("/proc/self/status").read_text().splitlines()))
    if role == "api_uid":
        require(not os.access(f"/run/user/{os.getuid()}/docker.sock", os.W_OK))
    require(resource.getrlimit(resource.RLIMIT_CORE)[0] == 0)
    info = DIRECTORY.lstat()
    require(stat.S_ISDIR(info.st_mode) and DIRECTORY.resolve() == DIRECTORY
            and info.st_uid == conf["worker_uid"] and info.st_gid == conf["shared_gid"]
            and stat.S_IMODE(info.st_mode) == 0o750)


def peer(sock):
    return struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def exact(sock, size, deadline):
    buf = bytearray()
    while len(buf) < size:
        sock.settimeout(max(0, deadline - time.monotonic()))
        chunk = sock.recv(min(size - len(buf), 65536))
        if not chunk:
            raise ConnectionError
        buf.extend(chunk)
    return bytes(buf)


def receive(sock, limit, deadline):
    size = int.from_bytes(exact(sock, 4, deadline), "big")
    require(0 < size <= limit)
    return exact(sock, size, deadline)


def send(sock, data, deadline):
    sock.settimeout(max(0, deadline - time.monotonic()))
    sock.sendall(len(data).to_bytes(4, "big"))
    sock.sendall(data)


def exchange(data, control=False):
    require(0 < len(data) <= 8192)
    conf = policy()
    identity(conf, "worker_uid" if control else "api_uid")
    info = SOCKET.lstat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid == conf["worker_uid"]
            and info.st_gid == conf["shared_gid"] and stat.S_IMODE(info.st_mode) == 0o660)
    deadline = time.monotonic() + 25
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(2)
        sock.connect(str(SOCKET))
        require(peer(sock) == conf["worker_uid"])
        send(sock, data, deadline)
        response = receive(sock, LIMIT, deadline)
        require(policy() == conf)
        return response


def canonical(body):
    """Allow only route points and the four local rendering parameters."""
    require(0 < len(body) <= 8192)
    query = parse_qs(body.decode("ascii"), strict_parsing=True, max_num_fields=4)
    require(set(query) == {"lonlats", "profile", "alternativeidx", "format"})
    require(query["profile"][0] in PROFILES.values() and query["format"] == ["geojson"]
            and query["alternativeidx"] == ["0"])
    points = query["lonlats"][0].split("|")
    require(2 <= len(points) <= 12)
    normalized = []
    for point in points:
        lon, lat = map(float, point.split(","))
        require(-180 <= lon <= 180 and -90 <= lat <= 90)
        normalized.append(f"{lon},{lat}")
    return urlencode(dict(lonlats="|".join(normalized), profile=query["profile"][0],
                          alternativeidx="0", format="geojson")).encode("ascii")


class PrivatePost:
    """Request-compatible transport. No HTTP client or host-port fallback."""
    def open(self, request, timeout):
        require(request.full_url == ENDPOINT and request.get_method() == "POST")
        stream = io.BytesIO(exchange(canonical(request.data)))
        stream.status = 200
        return stream
