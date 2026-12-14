import json
import pytest

import mountain_trip_catalogue as catalogue


@pytest.fixture
def record(tmp_path, monkeypatch):

    monkeypatch.setattr(catalogue, "ROOT", tmp_path)

    return {
        "name": "Synthetic QA route",
        "region": "iq",
        "mountain_osm_id": 123,
        "published": True,
        "source": "QA TEST ONLY",
        "safety_review": "Synthetic fixture",
        "trailhead_verified": True,
        "return_verified": True,
        "safety_verified": True,
        "navigation_verified": True,
        "trailhead": [10.0, 60.0],
        "summit": [10.01, 60.01],
        "ascent": [
            [10.0, 60.0],
            [10.01, 60.01]
        ],
        "return": [
            [10.01, 60.01],
            [10.0, 60.0]
        ]
    }


def save(record):
    path = catalogue.ROOT / "qa-route.json"
    path.write_text(json.dumps(record))


def test_reviewed_route(record):
    save(record)
    result = catalogue.find_mountain_trips("iq", 123)
    assert result["navigation_allowed"] is True
    assert len(result["trips"]) == 1


def test_empty_catalogue(record):
    result = catalogue.find_mountain_trips("iq", 123)
    assert result["navigation_allowed"] is False
    assert result["trips"] == []


def test_wrong_mountain(record):
    save(record)
    result = catalogue.find_mountain_trips("iq", 456)
    assert result["navigation_allowed"] is False


def test_wrong_region(record):
    save(record)
    result = catalogue.find_mountain_trips("ir", 123)
    assert result["navigation_allowed"] is False


def test_unpublished(record):
    record["published"] = False
    save(record)
    result = catalogue.find_mountain_trips("iq", 123)
    assert result["navigation_allowed"] is False


def test_unverified(record):
    record["safety_verified"] = False
    save(record)
    result = catalogue.find_mountain_trips("iq", 123)
    assert result["navigation_allowed"] is False


def test_corrupt_file(record):
    path = catalogue.ROOT / "broken.json"
    path.write_text("{invalid")
    result = catalogue.find_mountain_trips("iq", 123)
    assert result["navigation_allowed"] is False


def test_invalid_region(record):
    with pytest.raises(ValueError):
        catalogue.find_mountain_trips("invalid", 123)


def test_no_automatic_publication(record):
    save(record)
    result = catalogue.find_mountain_trips("iq", 123)
    assert result["automatic_publication"] is False


def test_independent_expedition_stages_and_changed_review(record, monkeypatch, member_session):
    import time
    import routing
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from pydantic import ValidationError

    origin = [9.99, 60]
    trailhead, summit = record["trailhead"], record["summit"]
    record.update(access_verified=True, access=[origin, trailhead], ascent_duration_s=1500)
    record["return"] = [summit, [10.008, 60.003], trailhead]
    record["ascent"] = [[*trailhead, 50], [*summit, 200]]
    save(record)
    trip = catalogue.find_mountain_trips("iq", 123)["trips"][0]
    assert "access" not in trip["stages"]
    requests = []

    def engine(plan):
        points = [[p.lon, p.lat] for p in plan.points]
        requests.append(points)
        line = points if points[0] == origin else record["return"]
        return {"geometry": {"type": "MultiLineString", "coordinates": [line]},
                "verification": "unverified", "distance_m": 1800, "duration_s": 1300,
                "elevation_profile": None}

    monkeypatch.setattr(routing, "calculate", engine)
    app = FastAPI()
    app.include_router(routing.router)
    path = "/api/routes/plan"

    def payload(stage, start):
        return dict(region="iq", mountain_osm_id=123, trip_id=trip["id"], revision=trip["revision"],
                    stage=stage, fix=dict(lon=start[0], lat=start[1], time=time.time()*1000, accuracy=5))

    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as c:
        c.headers["origin"]="http://localhost"
        c.cookies.set("kurdway_customer",member_session,path="/api")
        access = payload("access", origin)
        assert c.post(path, json=access, headers={"forwarded": "untrusted"}).status_code == 403
        assert c.post(path, json=dict(access, navigation_allowed=True)).status_code == 422
        assert c.post(path, json=payload("return", origin)).status_code == 409
        stale = payload("access", origin)
        stale["fix"]["time"] -= 15000
        assert c.post(path, json=stale).status_code == 409
        with pytest.raises(ValidationError):
            routing.StagePlan(**dict(access, fix=dict(access["fix"], accuracy=21)))
        for stage, start in (("access", origin), ("ascent", trailhead), ("return", summit)):
            response = c.post(path, json=payload(stage, start))
            assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
            result = response.json()
            assert result["stage"] == stage and result["navigation_allowed"]
            assert result["coverage"] == "reviewed_line"
            if stage == "ascent":
                assert result["duration_s"] == 1500
                assert result["elevation_profile"]["samples"][-1]["elevation_m"] == 200
            if stage == "return":
                assert result["geometry"]["coordinates"] == [record["return"]]
        assert requests == [[origin, trailhead], [summit, trailhead]]
        record["return"] = [summit, trailhead]  # engine shortcut with matching endpoints
        assert c.post(path, json=payload("return", summit)).status_code == 409
        record["return_verified"] = False
        save(record)
        assert c.post(path, json=access).status_code == 409
        assert len(requests) == 3
