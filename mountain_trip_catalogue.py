"""Read-only catalogue for reviewed mountain trips."""

import json
import logging
from pathlib import Path

from mountain_trip import build_mountain_trip

ROOT = (
    Path(__file__).resolve().parent
    / "trail-data"
    / "reviewed"
)

REGIONS = {"ir", "iq", "tr", "sy"}


def find_mountain_trips(region, mountain_osm_id, *, include_access=False):

    if region not in REGIONS:
        raise ValueError("Invalid region")

    mountain_osm_id = int(mountain_osm_id)

    if mountain_osm_id <= 0:
        raise ValueError("Invalid mountain ID")

    trips = []

    for path in sorted(ROOT.glob("*.json")):

        try:
            if path.is_symlink():
                continue

            if path.stat().st_size > 10 * 1024 * 1024:
                continue

            record = json.loads(path.read_text())

            if record.get("region") != region:
                continue

            if record.get("mountain_osm_id") != mountain_osm_id:
                continue

            if record.get("published") is not True:
                continue

            trip = build_mountain_trip(record, include_access=include_access)

            if trip.get("navigation_allowed") is True:

                trip["id"] = path.stem
                trip["name"] = record["name"]

                trips.append(trip)

        except Exception:
            logging.getLogger(__name__).exception(
                "Rejected mountain route: %s", path.name
            )

    return {
        "region": region,
        "mountain_osm_id": mountain_osm_id,
        "trips": trips,
        "navigation_allowed": bool(trips),
        "automatic_publication": False
    }
