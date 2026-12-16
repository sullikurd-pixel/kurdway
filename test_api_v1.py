"""Private API contracts, with isolated member data and no live routing."""
from contextlib import closing
import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
import account
import database
import api_access
from server import app

SESSION = "/api/v1/session"
LOGOUT = "/api/v1/logout"
ROUTES = ("/api/routes/plan", "/api/v1/routes/plan")
POINTS = {"points": [{"lon": 10, "lat": 60}, {"lon": 10.01, "lat": 60.01}]}


@pytest.fixture
def client(member_session):
    c = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 1111),
                   headers={"origin": "http://localhost"})
    c.cookies.set(account.COOKIE, member_session, path="/api")
    yield c
    c.close()


def change(sql):
    with closing(database.connect()) as db, db:
        db.execute(sql)


def test_session_and_logout(client, member_session):
    result = client.get(SESSION)
    assert result.json()["role"] == "user" and member_session not in result.text
    assert "no-store" in result.headers["cache-control"]
    assert client.post(LOGOUT, headers={"origin": "null"}).status_code == 403
    assert client.post(LOGOUT, json={"role": "admin"}).status_code == 422
    assert client.post(LOGOUT, json={}).json() == {"ok": True}
    client.cookies.set(account.COOKIE, member_session, path="/api")
    assert client.get(SESSION).status_code == 401
    assert client.get("/api/account/me").status_code == 401


@pytest.mark.parametrize("sql", ["UPDATE customer_sessions SET expires=0", "UPDATE users SET blocked=1",
                                 "UPDATE users SET role='admin'", "DELETE FROM customer_sessions"])
def test_account_changes_deny_access(client, sql):
    change(sql)
    assert client.get(SESSION).status_code == 401


def test_reject_ambiguous_and_forwarded(client, member_session):
    for header in ("Authorization", "X-Role", "X-Forwarded-For", "Forwarded", "X-Real-IP"):
        assert client.get(SESSION, headers={header: "other"}).status_code == 403
    cookie = f"{account.COOKIE}={member_session}"
    assert client.get(SESSION, headers={"Cookie": cookie+"; "+cookie}).status_code == 401
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/docs").status_code == 404


def preview(plan):
    return {"geometry": {"type": "MultiLineString", "coordinates": [[[10,60],[10.01,60.01]]]},
            "distance_m": 1200, "duration_s": 900, "instructions": [], "verification": "unverified"}


def test_legacy_and_v1_match(client, monkeypatch):
    monkeypatch.setattr("routing.calculate", preview)
    results = [client.post(url, json=POINTS) for url in ROUTES]
    assert all(r.status_code == 200 and "no-store" in r.headers["cache-control"] for r in results)
    assert results[0].json() == results[1].json()
    assert results[0].json()["navigation_allowed"] is False
    client.cookies.clear()
    for url in ROUTES:
        assert client.post(url, json=POINTS).status_code == 401


@pytest.mark.parametrize("url", ROUTES)
def test_inflight_revocation(client, monkeypatch, url):
    def revoke(plan):
        change("DELETE FROM customer_sessions")
        return preview(plan)
    monkeypatch.setattr("routing.calculate", revoke)
    assert client.post(url, json=POINTS).status_code == 401


def test_stale_review_during_stage(client, monkeypatch):
    import time
    from routing import StagePlan
    revision = "a"*64
    calls = []
    def lookup(*args, **kwargs):
        calls.append(True)
        return {"trips":[{"id":"fixture","revision":revision if len(calls)==1 else "b"*64,
                          "navigation_allowed":True,"trailhead":[10,60],"summit":[10.01,60.01],
                          "stages":{"access": {"navigation_allowed":True,"geometry":{
                              "coordinates":[[10.01,60.01],[10,60]]}}}}],"navigation_allowed":True}
    def engine(plan):
        item=preview(plan)
        item["geometry"]["coordinates"][0].reverse()
        return item
    monkeypatch.setattr("mountain_trip_catalogue.find_mountain_trips",lookup)
    monkeypatch.setattr("routing.calculate",engine)
    query=StagePlan(stage="access",region="iq",mountain_osm_id=1,trip_id="fixture",revision=revision,
                    fix=dict(lon=10.01,lat=60.01,accuracy=4,time=time.time()*1000))
    assert client.post(ROUTES[1],json=query.model_dump()).status_code == 409
    assert len(calls)==2


def test_limits_redaction_and_csrf(client, member_session, caplog, monkeypatch):
    url = ROUTES[1]
    client.headers.pop("origin")
    assert client.post(url, json=POINTS).status_code == 403
    client.headers["origin"]="http://localhost"
    assert client.post(url, content=b"x"*8193).status_code == 413
    assert client.post(url, content=iter([b"x"*4096,b"x"*4097])).status_code == 413
    assert client.post(url, content=b'{"role":1,"role":2}',headers={"content-type":"application/json"}).status_code==422
    assert client.post(url, json=dict(POINTS, role="admin")).status_code == 422
    marker = "44.12345678"
    def fail(plan):
        raise RuntimeError(member_session + marker)
    monkeypatch.setattr("routing.calculate",fail)
    for payload, expected in (({"fix": marker},422),(POINTS,503)):
        result=client.post(url,json=payload,headers={"X-Request-ID":marker})
        assert result.status_code==expected
        assert result.json()["request_id"]==result.headers["x-request-id"]
        assert "no-store" in result.headers["cache-control"]
        for private in (member_session,marker):
            assert private not in result.text+caplog.text


def test_bounded_quota_recovery(client,monkeypatch):
    monkeypatch.setattr("routing.calculate",preview)
    limiter=api_access.Quota(1,capacity=1,seconds=60)
    monkeypatch.setattr(api_access,"members",limiter)
    assert client.post(ROUTES[0],json=POINTS).status_code==200
    blocked=client.post(ROUTES[1],json=POINTS)
    assert blocked.status_code==429 and int(blocked.headers["retry-after"])>0
    with pytest.raises(HTTPException) as exc:
        limiter.charge(2)
    assert exc.value.status_code==429 and len(limiter.entries)==1
    limiter.entries[1]=(0,1)
    assert client.post(ROUTES[1],json=POINTS).status_code==200
    monkeypatch.setattr(api_access,"clients",api_access.Quota(1))
    assert client.get(SESSION).status_code==200
    assert client.get(SESSION,headers={"X-Forwarded-For":"other"}).status_code==403
    assert client.get(SESSION).status_code==429


def test_concurrent_engine_slot(client,monkeypatch):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    entered, finish=Event(),Event()
    def slow(plan):
        entered.set()
        assert finish.wait(5)
        return preview(plan)
    monkeypatch.setattr("routing.calculate",slow)
    with ThreadPoolExecutor(1) as pool:
        future=pool.submit(client.post,ROUTES[0],json=POINTS)
        try:
            assert entered.wait(5)
            assert client.post(ROUTES[1],json=POINTS).status_code==429
        finally:
            finish.set()
        assert future.result().status_code==200


def test_engine_location_never_in_url(monkeypatch):
    import routing
    requests=[]
    class Adapter:
        def open(self,request,timeout):
            requests.append(request)
            raise OSError()
    monkeypatch.setattr(routing,"build_opener",lambda *a:Adapter())
    monkeypatch.setattr(routing,"PrivatePost",Adapter)
    monkeypatch.setenv("KURDWAY_VALHALLA_ENABLED","1")
    for mode in ("1","0"):
        monkeypatch.setenv("KURDWAY_BROUTER_ENABLED",mode)
        with pytest.raises(HTTPException):
            routing.calculate(routing.Plan(**POINTS))
    assert len(requests)==2
    for request in requests:
        assert "?" not in request.full_url and request.get_method()=="POST"
        assert b"10.01" in request.data


def test_ownership_logout(client):
    import secrets
    import time
    other=account.digest(secrets.token_urlsafe(32))
    with closing(database.connect()) as db,db:
        db.execute("INSERT INTO users(id,email,email_verified_at) VALUES(2,'other@example.com',CURRENT_TIMESTAMP)")
        db.execute("INSERT INTO customer_sessions VALUES(?,2,?)",(other,int(time.time())+600))
    assert client.post(LOGOUT,json={"user_id":2}).status_code==422
    assert client.post(LOGOUT,json={}).status_code==200
    with closing(database.connect()) as db:
        assert db.execute("SELECT token_hash FROM customer_sessions").fetchall()==[(other,)]


def test_isolated_wal_restore_and_revocation(client, tmp_path):
    import backup
    import hashlib
    path = database.STORE / "development.sqlite3"
    with closing(database.connect()) as conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        conn.execute("UPDATE users SET plan='premium'")
        conn.commit()
        snapshot=backup.backup(path,tmp_path/"backups")
        assert client.post(LOGOUT,json={}).status_code==200
        before=hashlib.sha256(snapshot.read_bytes()).digest()
        assert backup.verify_member_restore(snapshot)=={
            "integrity":"ok","sessions":0,"activation_allowed":False}
        assert hashlib.sha256(snapshot.read_bytes()).digest()==before
        assert conn.execute("SELECT count(*) FROM customer_sessions").fetchone()==(0,)
        assert conn.execute("PRAGMA integrity_check").fetchall()==[("ok",)]


def test_integrations_receive_no_private_data(client):
    from dataclasses import asdict
    assert len(api_access.INTEGRATIONS)==6 and all(v is None for v in api_access.INTEGRATIONS.values())
    before = api_access.summary()
    assert client.get(SESSION).status_code==200
    after = api_access.summary()
    assert after.success==before.success+1
    assert all(type(v) is int for v in asdict(after).values())


def test_legacy_and_v1_private_contracts():
    paths = app.openapi()["paths"]
    for url in ROUTES:
        assert paths[url]["post"]["requestBody"]["required"]
    assert paths[ROUTES[0]]["post"]["requestBody"] == paths[ROUTES[1]]["post"]["requestBody"]
    assert "get" in paths[SESSION] and "post" in paths[LOGOUT]


def test_private_brouter_contract(client, monkeypatch):
    """Both API versions require POST and never retry with a coordinate URL."""
    import io
    import json
    from urllib.parse import parse_qs

    calls = []

    class Engine:
        status = 200

        def open(self, request, timeout):
            assert request.full_url == "http://127.0.0.1:17777/brouter"
            assert request.get_method() == "POST"
            assert request.get_header("Cache-control") == "no-store"
            assert parse_qs(request.data.decode()) == {
                "lonlats": ["10.0,60.0|10.01,60.01"], "profile": ["hiking-mountain"],
                "alternativeidx": ["0"], "format": ["geojson"]}
            calls.append(self.status)
            response = io.BytesIO(json.dumps({
                "type": "FeatureCollection", "features": [{
                    "geometry": {"type": "LineString", "coordinates": [[10,60],[10.01,60.01]]},
                    "properties": {"track-length": "1250", "total-time": "910",
                                   "filtered ascend": "12"}}]}).encode())
            response.status = self.status
            return response

    engine = Engine()
    monkeypatch.setenv("KURDWAY_BROUTER_ENABLED", "1")
    monkeypatch.setattr("routing.PrivatePost", lambda: engine)
    for url in ROUTES:
        engine.status = 200
        response = client.post(url, json=POINTS)
        assert response.status_code == 200
        assert response.json()["navigation_allowed"] is False
        assert response.json()["verification"] == "unverified"
        for engine.status in (405, 206):
            error = client.post(url, json=POINTS)
            assert error.status_code == 503 and "10.01" not in error.text
    assert calls == [200, 405, 206] * 2


def test_local_api_timings(client, monkeypatch):
    """Synthetic benchmark. Only aggregate times leave the fixture."""
    from statistics import median, quantiles
    from time import perf_counter_ns

    monkeypatch.setattr("routing.calculate", preview)
    for label, call in (("session", lambda: client.get(SESSION)),
                        ("plan", lambda: client.post(ROUTES[1], json=POINTS))):
        samples = []
        for _ in range(25):
            start = perf_counter_ns()
            response = call()
            samples.append((perf_counter_ns() - start) / 1e6)
            assert response.status_code == 200
        p95 = quantiles(samples, n=100, method="inclusive")[94]
        print(f"\nKW_TIMING {label} {median(samples):.3f} {p95:.3f}")


def test_private_socket_transport(client, monkeypatch, tmp_path, caplog):
    """Real Unix framing with a synthetic same-process peer and fixture geometry."""
    import os
    import socket
    import threading
    import json
    import routing_channel as ch
    import routing_runtime as rt

    endpoint = tmp_path/"planner.sock"
    uid = os.getuid()
    monkeypatch.setattr(ch,"SOCKET",endpoint)
    monkeypatch.setattr(ch,"identity",lambda *a:None)
    conf = dict(worker_uid=uid, shared_gid=os.getgid())
    monkeypatch.setattr(ch,"policy",lambda:conf)
    monkeypatch.setenv("KURDWAY_BROUTER_ENABLED","1")
    monkeypatch.setattr("routing.build_opener",lambda *a: pytest.fail("No network fallback"))
    requests = []

    class Synthetic:
        def plan(self, data):
            requests.append(ch.canonical(data))
            return json.dumps({"type":"FeatureCollection","features":[{
                "geometry":{"type":"LineString","coordinates":[[10,60],[10.01,60.01]]},
                "properties":{"track-length":"1250","total-time":"910","filtered ascend":"12"}}]}).encode()

    def reply():
        for _ in ROUTES:
            conn, _ = listener.accept()
            with conn:
                rt.handle(conn, Synthetic(), dict(api_uid=uid,worker_uid=uid+1))

    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(endpoint))
        endpoint.chmod(0o660)
        listener.listen(1)
        listener.settimeout(4)
        thread = threading.Thread(target=reply)
        thread.start()
        for url in ROUTES:
            response = client.post(url,json=POINTS)
            assert response.status_code == 200 and not response.json()["navigation_allowed"]
        thread.join(5)
        assert not thread.is_alive() and len(requests)==2
        conf["worker_uid"] += 1
        assert client.post(ROUTES[1],json=POINTS).status_code==503
    assert "10.01" not in caplog.text
