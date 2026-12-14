"""Reviewed mountain trip planning."""

import hashlib
import json
from math import isfinite
from elevation_profile import build_elevation_profile
from trail_geometry import distance
from trail_safety import check_lines


def point(value):
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise ValueError("Invalid coordinates")

    if any(type(n) not in (int, float) for n in value[:2]):
        raise ValueError("Non-numeric coordinates")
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


def _reviewed_stage(record, name, line, meters):
    """Reviewed geometry is distinct from a current condition or safety guarantee."""
    duration = record.get(name + "_duration_s")
    if duration is not None and (type(duration) is not int or not 0 < duration <= 31_536_000):
        raise ValueError("Invalid documented duration")
    return {
        "stage": name, "geometry": {"type": "LineString", "coordinates": line},
        "distance_m": meters, "duration_s": duration,
        "elevation_profile": build_elevation_profile(record[name], record["source"]),
        "coverage": "reviewed_line", "validation": "reviewed_endpoints",
        "navigation_allowed": True, "source": record["source"]
    }


def build_mountain_trip(record, *, include_access=False):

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

    if any(not isinstance(record.get(k), str) or not record[k].strip()
           for k in ("source", "safety_review")):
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

    stages = {"ascent": _reviewed_stage(record, "ascent", ascent, ascent_m),
              "return": _reviewed_stage(record, "return", descent, descent_m)}
    if include_access and record.get("access_verified") is True:
        access, access_m = route_line(record["access"])
        if distance(access[-1], start) > 10:
            raise ValueError("Access must end at the reviewed trailhead")
        stages["access"] = _reviewed_stage(record, "access", access, access_m)
    revision = hashlib.sha256(json.dumps(record, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return {
        "revision": revision, "stages": stages,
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
