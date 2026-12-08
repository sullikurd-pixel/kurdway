"""KurdWay mountain trail coverage lookup."""

import json
import math
import sqlite3

from pathlib import Path
from contextlib import closing
from database import connect

ROOT = Path.home() / "KURDWAY" / "osm-data"

def mountain_coverage(region, mountain_osm_id):

    if region not in ("ir","iq","tr","sy"):
        raise ValueError("Invalid region")

    with closing(connect()) as db:

        peak = db.execute("""
            SELECT latitude, longitude
            FROM geographic_peaks
            WHERE region=? AND osm_id=?
        """,(region,mountain_osm_id)).fetchone()

    if peak is None:
        return {
            "status":"mountain_not_found",
            "navigation_allowed":False
        }

    lat,lon = map(float,peak)

    if not (
        math.isfinite(lat)
        and math.isfinite(lon)
        and abs(lat)<85
        and abs(lon)<=180
    ):
        raise ValueError("Invalid mountain coordinates")

    pointer = json.loads(
        (ROOT/"active-spatial-index.json").read_text()
    )

    filename = pointer["database"]

    if Path(filename).name != filename:
        raise ValueError("Invalid database filename")

    source = ROOT / filename

    if not source.is_file():
        raise FileNotFoundError("Spatial index missing")

    results = {}

    with closing(sqlite3.connect(
        source.as_uri()+"?mode=ro",uri=True
    )) as db:

        for radius in (1,3,5):

            dlat = radius / 111.0
            dlon = radius / (
                111.0*math.cos(math.radians(lat))
            )

            rows = db.execute("""
                SELECT t.highway, COUNT(*)
                FROM trail_bounds b
                JOIN trails t ON t.id=b.id
                WHERE t.region=?
                AND b.min_lon<=?
                AND b.max_lon>=?
                AND b.min_lat<=?
                AND b.max_lat>=?
                GROUP BY t.highway
            """,(
                region,
                lon+dlon,lon-dlon,
                lat+dlat,lat-dlat
            )).fetchall()

            categories = dict(rows)

            results[str(radius)] = {
                "segments":sum(categories.values()),
                "categories":categories
            }

    return {
        "status":"available",
        "region":region,
        "mountain_osm_id":mountain_osm_id,
        "coverage":results,
        "method":"bounding_box_overlap",
        "source":"OpenStreetMap / Geofabrik",
        "trailhead_verified":False,
        "navigation_allowed":False
    }
