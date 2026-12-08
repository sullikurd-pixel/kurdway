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
