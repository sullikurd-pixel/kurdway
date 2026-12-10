"""Validated route elevation profiles for KurdWay."""

import math

EARTH_RADIUS = 6371000


def distance(a, b):
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = math.radians(b[0] - a[0])

    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * EARTH_RADIUS * math.asin(
        math.sqrt(min(1, h))
    )


def valid_number(value):
    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def build_elevation_profile(
    coordinates,
    source="BRouter"
):
    if not isinstance(source, str):
        return None

    if not source.strip() or len(source) > 500:
        return None

    if not isinstance(coordinates, list):
        return None

    if not 2 <= len(coordinates) <= 100000:
        return None

    for p in coordinates:
        if not isinstance(p, (list, tuple)):
            return None

        if len(p) < 3:
            return None

        if not all(valid_number(v) for v in p[:3]):
            return None

        if not -180 <= p[0] <= 180:
            return None

        if not -85 <= p[1] <= 85:
            return None

        if not -500 <= p[2] <= 9000:
            return None

    samples = [
        {
            "distance_m": 0,
            "elevation_m": coordinates[0][2]
        }
    ]

    total = 0.0

    for a, b in zip(coordinates, coordinates[1:]):
        length = distance(a, b)

        if length == 0:
            if a[2] != b[2]:
                return None
            continue

        if length > 10000 or abs(b[0] - a[0]) > 180:
            return None

        total += length

        samples.append({
            "distance_m": total,
            "elevation_m": b[2]
        })

    if len(samples) < 2:
        return None

    return {
        "source": source,
        "samples": samples
    }
