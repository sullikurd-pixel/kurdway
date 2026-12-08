"""Temporary precautionary navigation restrictions."""

from fastapi import HTTPException

# Product restriction, not a surveyed minefield boundary.
RESTRICTED_AREAS = [
    {
        "name": "Halgurd",
        "south": 36.70,
        "north": 36.78,
        "west": 44.82,
        "east": 44.92
    }
]

def intersects(a, b, area):

    low, high = 0.0, 1.0

    for start, end, minimum, maximum in (
        (a[0], b[0], area["west"], area["east"]),
        (a[1], b[1], area["south"], area["north"])
    ):
        delta = end - start

        if delta == 0:
            if not minimum <= start <= maximum:
                return False
            continue

        t1 = (minimum - start) / delta
        t2 = (maximum - start) / delta

        low = max(low, min(t1, t2))
        high = min(high, max(t1, t2))

        if low > high:
            return False

    return True

def check_lines(lines):

    for area in RESTRICTED_AREAS:

        for line in lines:

            for a, b in zip(line, line[1:]):

                if intersects(a, b, area):

                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Navigation unavailable in the "
                            + area["name"]
                            + " restricted review area. "
                            "Reported landmine and unexploded "
                            "ordnance risk. Local safety "
                            "verification required."
                        )
                    )

def check_waypoints(plan):

    points = [
        [p.lon, p.lat] for p in plan.points
    ]

    for point in points:
        check_lines([[point, point]])

def check_route(result):

    geometry = result["geometry"]

    if geometry["type"] != "MultiLineString":
        raise HTTPException(
            503, "Unsupported route geometry"
        )

    check_lines(geometry["coordinates"])

    return result
