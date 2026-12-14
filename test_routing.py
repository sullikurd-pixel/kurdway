import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routing import router, decode_shape, normalize_route

def encode(points):
    out=[]
    prev=[0,0]
    for point in points:
        for i,v in enumerate(point):
            delta=round(v*1e6)-prev[i]
            prev[i]+=delta
            n=~(delta<<1) if delta<0 else delta<<1
            while n>=32:
                out.append(chr((n&31|32)+63)); n>>=5
            out.append(chr(n+63))
    return "".join(out)

def test_geometry_and_units():
    shape=encode([(36.2,44.0),(36.21,44.01)])
    data={"trip":{"status":0,"units":"kilometers","summary":{"length":1.5,"time":1200},"legs":[{"shape":shape,"maneuvers":[{"instruction":"Continue","length":1.5,"time":1200}]}]}}
    result=normalize_route(data)
    assert result["geometry"]["coordinates"]==[[[44.0,36.2],[44.01,36.21]]]
    assert result["distance_m"]==1500
    assert result["duration_s"]==1200
    assert result["verification"]=="unverified"
    data["trip"]["units"]="miles"
    with pytest.raises(ValueError): normalize_route(data)

@pytest.mark.parametrize("shape",["","?","~","??"])
def test_invalid_shape(shape):
    with pytest.raises(ValueError): decode_shape(shape)

def test_engine_disabled(monkeypatch, member_session):
    monkeypatch.delenv("KURDWAY_VALHALLA_ENABLED",raising=False)
    app=FastAPI();app.include_router(router)
    with TestClient(app,base_url="http://localhost",client=("127.0.0.1",12345)) as c:
        c.headers["origin"]="http://localhost"
        c.cookies.set("kurdway_customer",member_session,path="/api")
        data={"points":[{"lat":36,"lon":44},{"lat":36.1,"lon":44.1}]}
        assert c.post("/api/routes/plan",json=data).status_code==503
        assert c.post("/api/routes/plan",json=data,headers={"Origin":"https://other.invalid"}).status_code==403
        assert c.post("/api/routes/plan",json={"points":[{"lat":91,"lon":44}]}).status_code==422


def test_route_must_reach_each_requested_stop_in_order():
    from routing import Plan, waypoint_offsets
    a, via, b = [44, 36], [44.01, 36], [44.02, 36]
    plan = Plan(points=[{"lon": lon, "lat": lat} for lon, lat in (a, via, b)])
    assert waypoint_offsets([[a, via], [via, b]], plan, separate_legs=True) == {"start": 0, "end": 0}
    assert waypoint_offsets([[a, via, b]], plan, separate_legs=False)["end"] == 0
    for lines in ([[a, b]], [[a, via], [[44.0105, 36], b]], [[a, via], [via, a]]):
        with pytest.raises(ValueError):
            waypoint_offsets(lines, plan, separate_legs=True)
    with pytest.raises(ValueError):
        waypoint_offsets([[a, b]], plan, separate_legs=False)


def test_route_request_privacy_and_validation(monkeypatch, member_session):
    import routing
    app = FastAPI()
    app.include_router(router)
    monkeypatch.setattr(routing, "calculate", lambda plan: {"verification": "unverified", "geometry":{"type":"LineString","coordinates":[[44,36],[44.1,36.1]]}})
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as c:
        c.headers["origin"]="http://localhost"
        c.cookies.set("kurdway_customer",member_session,path="/api")
        data = {"points": [{"lat": 36, "lon": 44}, {"lat": 36.1, "lon": 44.1}]}
        assert "no-store" in c.post("/api/routes/plan", json=data).headers["cache-control"]
        assert c.post("/api/routes/plan", json=data, headers={"Forwarded": "for=localhost"}).status_code == 403
        data["points"][0]["lat"] = True
        assert c.post("/api/routes/plan", json=data).status_code == 422
