import copy
import pytest

from mountain_trip import build_mountain_trip


@pytest.fixture
def sample():
    # Synthetic test geometry only.
    # Never publish as a real hiking route.

    return {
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
            [10.005, 60.006],
            [10.01, 60.01]
        ],
        "return": [
            [10.01, 60.01],
            [10.007, 60.003],
            [10.0, 60.0]
        ]
    }


def test_complete_trip(sample):
    result = build_mountain_trip(sample)

    assert result["navigation_allowed"] is True
    assert result["total_m"] > 0
    assert result["ascent"]["type"] == "LineString"
    assert result["return"]["type"] == "LineString"


@pytest.mark.parametrize("flag", [
    "trailhead_verified",
    "return_verified",
    "safety_verified",
    "navigation_verified"
])
def test_unverified_route_blocked(sample, flag):
    sample[flag] = False

    result = build_mountain_trip(sample)

    assert result["navigation_allowed"] is False


def test_wrong_start(sample):
    sample["ascent"][0] = [11.0, 60.0]

    with pytest.raises(ValueError):
        build_mountain_trip(sample)


def test_missing_source(sample):
    del sample["source"]

    with pytest.raises(ValueError):
        build_mountain_trip(sample)


def test_invalid_coordinates(sample):
    sample["summit"] = [999, 999]

    with pytest.raises(ValueError):
        build_mountain_trip(sample)


def test_restricted_area(sample):
    from fastapi import HTTPException

    sample["trailhead"] = [44.85, 36.74]
    sample["summit"] = [44.86, 36.75]

    sample["ascent"] = [
        sample["trailhead"],
        sample["summit"]
    ]

    sample["return"] = list(reversed(sample["ascent"]))

    with pytest.raises(HTTPException) as error:
        build_mountain_trip(sample)

    assert error.value.status_code == 409
