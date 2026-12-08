"""Discover existing local OSM trail geometries."""

import json
from pathlib import Path
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone

from database import connect
from trail_geometry import inspect_geometry

ROOT = Path("trail-data")
REGIONS = ("ir", "iq", "tr", "sy")

ALLOWED = {
    "path", "footway", "track", "steps"
}

stamp = datetime.now(timezone.utc)
stamp_id = stamp.strftime("%Y%m%d-%H%M%S-%f")

records = {region: {} for region in REGIONS}
rejected = Counter()

print("===== LOCAL DATABASE ANALYSIS =====")

with closing(connect()) as db:

    db.execute("PRAGMA query_only=ON")

    for table in (
        "geographic_peaks",
        "geographic_places",
        "public_geo_expansion"
    ):

        count = db.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(table, count)

    print("\n===== AVAILABLE CATEGORIES =====")

    for category, count in db.execute("""
        SELECT category, COUNT(*)
        FROM public_geo_expansion
        GROUP BY category
        ORDER BY COUNT(*) DESC
    """):
        print(category, count)

    print("\n===== DISCOVER LOCAL TRAILS =====")

    for region, osm_type, osm_id, tags, geometry in db.execute("""
        SELECT region, osm_type, osm_id, tags, geometry
        FROM public_geo_expansion
        WHERE osm_type = 'way'
    """):

        if region not in REGIONS:
            continue

        try:

            tags = json.loads(tags)
            geometry = json.loads(geometry)

            if tags.get("highway") not in ALLOWED:
                continue

            if geometry.get("type") != "LineString":
                rejected["unsupported_geometry"] += 1
                continue

            metrics = inspect_geometry(geometry)

            if metrics["mapped_distance_m"] <= 0:
                rejected["invalid_distance"] += 1
                continue

            osm_id = int(osm_id)

            if osm_id <= 0:
                raise ValueError("Invalid OSM ID")

            records[region][osm_id] = {
                "type": "way",
                "id": osm_id,
                "tags": tags,
                "geometry": [
                    {"lon": p[0], "lat": p[1]}
                    for p in geometry["coordinates"]
                ]
            }

        except (ValueError, KeyError, TypeError, AttributeError):
            rejected["invalid_record"] += 1

print("\n===== SAVE INTERNAL SOURCE DATA =====")

total = 0

for region in REGIONS:

    elements = list(records[region].values())

    print(region.upper(), len(elements), "segments")

    if not elements:
        continue

    result = {
        "region": region,
        "source": "OpenStreetMap",
        "source_origin": "local public_geo_expansion",
        "license": "ODbL",
        "retrieved_at": None,
        "extracted_at": stamp.isoformat(),
        "verification": "unverified",
        "navigation_verified": False,
        "automatic_publication": False,
        "elements": elements
    }

    output = ROOT / "sources" / (
        f"{region}-local-v3-{stamp_id}.json"
    )

    temporary = output.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(result, ensure_ascii=False)
    )

    temporary.replace(output)

    total += len(elements)

print("\n===== COLLECTOR V3 RESULT =====")
print("LOCAL SEGMENTS FOUND:", total)
print("REJECTED:", dict(rejected))
print("DATABASE MODIFIED: NO")
print("NAVIGATION APPROVED: 0")
