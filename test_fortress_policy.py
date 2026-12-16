"""Regression tests for KurdWay Fortress policy."""

import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent

POLICY = json.loads(
    (ROOT / "governance/fortress_policy.json").read_text()
)


def test_founder():
    assert POLICY["founder"] == "Sulli Kurd"


def test_production_not_approved():
    assert POLICY["production_approved"] is False


def test_founder_approval():
    assert POLICY["release_requirements"][
        "founder_approval_required"
    ] is True


@pytest.mark.parametrize("key", [
    "automatic_production_deployment",
    "force_push_allowed",
    "branch_deletion_allowed",
    "unreviewed_security_findings_allowed"
])
def test_release_restrictions(key):
    assert POLICY["release_requirements"][key] is False


@pytest.mark.parametrize("key", [
    "protected_production_branch",
    "pull_request_required"
])
def test_required_protection(key):
    assert POLICY["release_requirements"][key] is True


@pytest.mark.parametrize("key", [
    "sell_personal_data",
    "sponsor_access_to_private_data"
])
def test_member_data_protection(key):
    assert POLICY["security_requirements"][key] is False


@pytest.mark.parametrize("key", [
    "modify_production_without_approval",
    "access_private_messages",
    "access_passwords",
    "access_private_gps_history",
    "change_own_permissions"
])
def test_robot_restrictions(key):
    assert POLICY["robot_permissions"][key] is False


def test_mandatory_quality_checks():

    assert set(
        POLICY["release_requirements"]["required_checks"]
    ) == {
        "KurdWay Development Quality",
        "KurdWay Security Gate"
    }


def test_high_risk_vulnerability_policy():

    release = POLICY["release_requirements"]

    assert release["critical_vulnerabilities_allowed"] == 0
    assert release["high_vulnerabilities_allowed"] == 0


def test_local_qa_reserve_and_growth():
    from governance.quality_gate import check_budget, MIB
    check_budget([2400*MIB, 2400*MIB], 1024*MIB, 479*MIB)
    for disk, memory, growth in ((2299, 2048, 0), (4096, 1023, 0), (4096, 4096, 480)):
        with pytest.raises(RuntimeError):
            check_budget([4096*MIB, disk*MIB], memory*MIB, growth*MIB)


def test_local_qa_rejects_subprocess_failure():
    import sys
    from governance.quality_gate import execute
    with pytest.raises(RuntimeError):
        execute([sys.executable, "-c", "raise SystemExit(1)"], 5)


def test_private_engine_policy_and_manifest(tmp_path):
    import hashlib
    import time
    import routing_channel as ch
    import routing_runtime as rt
    policy = dict(api_uid=101, worker_uid=102, shared_gid=103, expires=int(time.time())+600,
                  prepaid=True, development=True, monthly_nok=100)
    assert ch.validate_policy(policy) == policy
    for changes in (dict(api_uid=102), dict(worker_uid=0), dict(expires=1), dict(prepaid=False),
                    dict(development=False), dict(monthly_nok=101), dict(monthly_nok=True)):
        with pytest.raises(PermissionError):
            ch.validate_policy(policy | changes)
    manifest = {}
    for i in range(8):
        path = tmp_path / f"{i}.rd5"
        path.write_bytes(bytes([i]))
        manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    rt.verify_segments(tmp_path, manifest)
    path.write_bytes(b"changed")
    with pytest.raises(PermissionError):
        rt.verify_segments(tmp_path, manifest)
    with pytest.raises(PermissionError):
        rt.Guard(tmp_path, 1)


def test_private_engine_isolation_and_inputs():
    import routing_channel as ch
    import routing_runtime as rt
    args = rt.docker_command(Path("/run/user/101/docker.sock"), rt.SEGMENTS)
    for option, value in (("--network","none"), ("--user","brouter"), ("--cap-drop","ALL"),
                          ("--memory","768m"), ("--log-driver","none"), ("--cpus","1")):
        assert args[args.index(option)+1] == value
    assert "--read-only" in args and "--pull=never" in args and "--rm" in args
    assert "-p" not in args and "--publish" not in args and "GET " not in rt.BRIDGE
    assert rt.FIXTURE.decode() not in " ".join(args)
    assert ch.canonical(rt.FIXTURE) == rt.FIXTURE
    for bad in (b"stop", rt.FIXTURE+b"&extra=1", rt.FIXTURE.replace(b"44.0092",b"NaN"),
                rt.FIXTURE.replace(b"hiking-mountain",b"../test"), b"x"*8193):
        with pytest.raises((ValueError, PermissionError)):
            ch.canonical(bad)


def test_private_engine_recovery_and_idle(monkeypatch):
    import routing_runtime as rt
    now = [0]
    workers = []

    class Broken:
        def __init__(self):
            workers.append(self)
            self.closed = False
        def close(self):
            self.closed = True

    def hang(worker):
        raise TimeoutError

    monkeypatch.setattr(rt, "health", hang)
    state = rt.Lifecycle(Broken, lambda: now[0])
    for at, after in ((0,2), (2,10), (10,40)):
        now[0] = at
        state.tick()
        assert state.next_check == after and workers[-1].closed
        now[0] = after - 1
        state.tick()
        assert state.worker is None
    now[0] = 40
    state.tick()
    assert state.stopped and state.exhausted and len(workers) == 4
    now[0] = 90
    state.tick()
    assert len(workers) == 4

    probes = []
    monkeypatch.setattr(rt, "health", lambda w: probes.append(w))
    state = rt.Lifecycle(Broken, lambda: now[0])
    state.tick()
    now[0] += 60
    state.tick()
    assert probes == [state.worker, state.worker]
    now[0] += 840
    state.tick()
    assert state.stopped and workers[-1].closed
    state.tick()
    assert len(workers) == 5


def test_private_worker_crash_never_replays(monkeypatch):
    import routing_runtime as rt
    monkeypatch.setattr(rt, "health", lambda w: None)
    calls = []

    class Worker:
        def route(self, data):
            calls.append(data)
            raise BrokenPipeError
        def close(self):
            pass

    now = [0]
    state = rt.Lifecycle(Worker, lambda: now[0])
    state.tick()
    with pytest.raises(BrokenPipeError):
        state.plan(rt.FIXTURE)
    now[0] = 2
    state.tick()
    assert state.worker and calls == [rt.FIXTURE]
    state.stop()
    state.tick()
    assert state.worker is None and not state.exhausted


def test_private_peer_and_frame_limits():
    import os
    import socket
    import time
    import routing_runtime as rt
    import routing_channel as ch
    a, b = socket.socketpair()
    with a, b:
        assert ch.peer(a) == os.getuid()
        with pytest.raises(PermissionError):
            rt.handle(a, None, dict(worker_uid=os.getuid()+1,api_uid=os.getuid()+2))
        b.sendall((8193).to_bytes(4,"big"))
        with pytest.raises(PermissionError):
            ch.receive(a,8192,time.monotonic()+1)
        with pytest.raises(TimeoutError):
            rt.read_pipe(a.fileno(),1,time.monotonic()+0.01,lambda:None)
        b.sendall(b"x")
        b.shutdown(socket.SHUT_WR)
        with pytest.raises(BrokenPipeError):
            rt.read_pipe(a.fileno(),2,time.monotonic()+1,lambda:None)


def test_private_pipe_rejects_mismatched_response(monkeypatch):
    import io
    import os
    from types import SimpleNamespace
    import routing_runtime as rt
    from governance.quality_gate import Budget

    worker = object.__new__(rt.Worker)
    worker.guard = Budget()
    read, write = os.pipe()
    send, receive = os.pipe()
    with os.fdopen(read, "rb") as source, os.fdopen(write, "wb", buffering=0) as output, \
            os.fdopen(send, "rb") as sent, os.fdopen(receive, "wb", buffering=0) as sink:
        worker.process = SimpleNamespace(stdin=sink, stdout=source, poll=lambda: None)
        monkeypatch.setattr(rt.secrets,"token_hex",lambda n:"a"*32)
        for malformed in (b"b"*32+b"00000005", b"a"*32+b"99999999", b"a"*32+b"00000002{}"):
            output.write(malformed)
            with pytest.raises(ValueError):
                worker.route(rt.FIXTURE)
            assert sent.read(40+len(rt.FIXTURE)).endswith(rt.FIXTURE)


def test_api_control_separation_and_manual_stop():
    import os
    import socket
    import time
    import routing_runtime as rt
    import routing_channel as ch
    uid = os.getuid()
    state = rt.Lifecycle(lambda:None)
    a, b = socket.socketpair()
    with a, b:
        deadline = time.monotonic()+2
        ch.send(b,b"stop",deadline)
        with pytest.raises(ConnectionError):
            rt.handle(a,state,dict(api_uid=uid,worker_uid=uid+1))
        assert not state.stopped
        ch.send(b,b"stop",deadline)
        rt.handle(a,state,dict(worker_uid=uid,api_uid=uid+1))
        assert state.stopped and ch.receive(b,32,deadline)==b"unavailable"
