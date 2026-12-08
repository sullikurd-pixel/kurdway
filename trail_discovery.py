"""KurdWay internal trail discovery and inventory."""

import json
import hashlib

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from trail_geometry import inspect_geometry

ROOT = Path(__file__).resolve().parent / "trail-data"

REGIONS = {
    "ir": "Rojhelat",
    "iq": "Basur",
    "tr": "Bakur",
    "sy": "Rojava"
}

def discover():

    records = {}
    rejected = 0

    files = sorted(
        (ROOT / "sources").glob("*.json")
    )

    for path in files:

        try:
            raw = path.read_bytes()
            data = json.loads(raw)
            region = data.get("region")

            if region not in REGIONS:
                continue

            elements = data.get("elements", [])

            for item in elements:

                if item.get("type") != "way":
                    continue

                tags = item.get("tags", {})

                if tags.get("highway") not in (
                    "path", "footway", "track", "steps"
                ):
                    continue

                try:

                    osm_id = int(item["id"])

                    if osm_id <= 0:
                        raise ValueError("Invalid OSM ID")

                    coords = [
                        [p["lon"], p["lat"]]
                        for p in item.get("geometry", [])
                    ]

                    geometry = {
                        "type": "LineString",
                        "coordinates": coords
                    }

                    metrics = inspect_geometry(geometry)

                    if metrics["mapped_distance_m"] <= 0:
                        raise ValueError("Empty route length")

                    key = f"{region}-way-{osm_id}"

                    record = {
                        "id": key,
                        "region": region,
                        "name": tags.get("name"),
                        "name_en": tags.get("name:en"),
                        "name_ckb": tags.get("name:ckb"),
                        "name_ku": tags.get("name:ku"),
                        "osm_id": osm_id,
                        "source": "OpenStreetMap",
                        "license": "ODbL",
                        "source_url":
                            f"https://www.openstreetmap.org/way/{osm_id}",
                        "source_file": path.name,
                        "source_sha256":
                            hashlib.sha256(raw).hexdigest(),
                        "retrieved_at": data.get("retrieved_at"),
                        "highway": tags.get("highway"),
                        "surface": tags.get("surface"),
                        "difficulty": tags.get("sac_scale"),
                        "access": tags.get("access"),
                        "foot": tags.get("foot"),
                        "distance_m":
                            metrics["mapped_distance_m"],
                        "points": metrics["points"],
                        "geometry": geometry,
                        "status": "pending_review",
                        "trailhead_verified": False,
                        "return_verified": False,
                        "safety_verified": False,
                        "navigation_verified": False,
                        "navigation_allowed": False,
                        "published": False
                    }

                    previous = records.get(key)

                    if previous is None or str(
                        record["retrieved_at"] or ""
                    ) >= str(previous["retrieved_at"] or ""):
                        records[key] = record

                except (KeyError, TypeError, ValueError):
                    rejected += 1

        except (OSError, ValueError, TypeError) as error:
            print("SOURCE ERROR:", path.name, error)
            rejected += 1

    ordered = sorted(
        records.values(), key=lambda r: r["id"]
    )

    output = ROOT / "discovery" / "inventory.json"

    result = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_files": len(files),
        "automatic_publication": False,
        "navigation_approved": 0,
        "records": ordered
    }

    temporary = output.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(result, ensure_ascii=False, indent=2)
    )
    temporary.replace(output)

    counts = Counter(r["region"] for r in ordered)

    print("===== KURDWAY TRAIL DISCOVERY =====")

    for region, name in REGIONS.items():
        print(name, ":", counts[region], "segments")

    print("SOURCE FILES:", len(files))
    print("UNIQUE SEGMENTS:", len(ordered))
    print("NAMED SEGMENTS:", sum(
        bool(r["name"] or r["name_en"] or
             r["name_ckb"] or r["name_ku"])
        for r in ordered
    ))
    print("REJECTED:", rejected)
    print("NAVIGATION APPROVED: 0")
    print("INVENTORY:", output)

    return result

if __name__ == "__main__":
    discover()
