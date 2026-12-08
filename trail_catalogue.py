"""Read-only KurdWay trail candidate status API."""

from pathlib import Path
from fastapi import APIRouter, Query
import json

router = APIRouter()

ROOT = Path(__file__).resolve().parent / "trail-data"

@router.get("/api/trails/status")
def trail_status(
    region: str = Query(pattern="^(iq|ir|tr|sy)$"),
    mountain_osm_id: int = Query(gt=0)
):
    routes = []

    for path in sorted((ROOT / "candidates").glob("*.json")):
        try:
            data = json.loads(path.read_text())

            if data.get("region") != region:
                continue

            if data.get("mountain_osm_id") != mountain_osm_id:
                continue

            routes.append({
                "id": data["id"],
                "name": data["name"],
                "mapped_distance_m": data.get("mapped_distance_m"),
                "difficulty": data.get("difficulty"),
                "source": data.get("source"),
                "hazards": data.get("hazards", []),
                "status": "pending_review",
                "navigation_allowed": False,
                "trailhead_verified": False
            })

        except (OSError, ValueError, KeyError, TypeError):
            continue

    return {
        "mountain_trips": _kw_mountain_trips(region, mountain_osm_id),
        "mountain_coverage": _kw_coverage(region,mountain_osm_id),
        "region": region,
        "mountain_osm_id": mountain_osm_id,
        "candidates": routes,
        "navigation_allowed": False,
        "automatic_publication": False
    }


def _kw_coverage(region, mountain_osm_id):
    import logging
    try:
        from smart_mountain import mountain_coverage
        return mountain_coverage(region, mountain_osm_id)
    except Exception:
        logging.getLogger(__name__).exception(
            "Mountain coverage failed"
        )
        return {
            "status":"unavailable",
            "navigation_allowed":False
        }


def _kw_mountain_trips(region, mountain_osm_id):
    import logging

    try:
        from mountain_trip_catalogue import find_mountain_trips

        return find_mountain_trips(
            region,
            mountain_osm_id
        )

    except Exception:
        logging.getLogger(__name__).exception(
            "Mountain trip catalogue unavailable"
        )

        return {
            "trips": [],
            "navigation_allowed": False,
            "automatic_publication": False
        }
