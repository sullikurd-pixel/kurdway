"""Reviewed mountain trip planning."""

from math import isfinite
from trail_geometry import distance
from trail_safety import check_lines


def point(value):
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise ValueError("Invalid coordinates")

    lon, lat = map(float, value[:2])

    if not (
        isfinite(lon) and isfinite(lat)
        and abs(lon) <= 180 and abs(lat) <= 90
    ):
        raise ValueError("Invalid coordinates")

    return [lon, lat]


def route_line(values):

    if not isinstance(values, list) or not 2 <= len(values) <= 100000:
        raise ValueError("Invalid route geometry")

    line = [point(v) for v in values]

    meters = sum(
        distance(a, b)
        for a, b in zip(line, line[1:])
    )

    if meters <= 0:
        raise ValueError("Empty route")

    check_lines([line])

    return line, round(meters, 1)


def build_mountain_trip(record):

    required = (
        "trailhead_verified",
        "return_verified",
        "safety_verified",
        "navigation_verified"
    )

    if not all(record.get(k) is True for k in required):
        return {
            "status": "pending_review",
            "navigation_allowed": False,
            "missing": [
                k for k in required
                if record.get(k) is not True
            ]
        }

    if not record.get("source") or not record.get("safety_review"):
        raise ValueError("Missing review documentation")

    start = point(record["trailhead"])
    summit = point(record["summit"])

    ascent, ascent_m = route_line(record["ascent"])
    descent, descent_m = route_line(record["return"])

    endpoints = [
        (ascent[0], start),
        (ascent[-1], summit),
        (descent[0], summit),
        (descent[-1], start)
    ]

    if any(distance(a, b) > 10 for a, b in endpoints):
        raise ValueError("Route endpoint mismatch")

    return {
        "status": "reviewed_route",
        "navigation_allowed": True,
        "trailhead": start,
        "summit": summit,
        "ascent": {
            "type": "LineString",
            "coordinates": ascent
        },
        "return": {
            "type": "LineString",
            "coordinates": descent
        },
        "ascent_m": ascent_m,
        "return_m": descent_m,
        "total_m": round(ascent_m + descent_m, 1),
        "source": record["source"]
    }
