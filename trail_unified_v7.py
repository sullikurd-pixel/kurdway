"""KurdWay unified regional trail registry."""

import json
import sqlite3

from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone

ROOT = Path.home() / "KURDWAY" / "osm-data"

REGIONS = {
    "ir": "rojhelat",
    "iq": "basur",
    "tr": "bakur",
    "sy": "rojava"
}

def connect(path):
    return sqlite3.connect(
        path.as_uri()+"?mode=ro", uri=True
    )

def count(db, table):
    return db.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]

def inspect_region(region, name):

    networks = sorted(
        ROOT.glob(f"{name}-network-*.sqlite3")
    )

    if not networks:
        raise RuntimeError("Network database missing")

    network = networks[-1]

    with closing(connect(network)) as net:

        metadata = dict(
            net.execute("SELECT key,value FROM metadata")
        )

        source_name = metadata["source_database"]

        if Path(source_name).name != source_name:
            raise ValueError("Invalid source filename")

        source = ROOT / source_name

        if not source.is_file():
            raise RuntimeError("Source database missing")

        assert net.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        nodes = count(net,"nodes")
        edges = count(net,"edges")
        ways = count(net,"ways")

        assert net.execute("""
            SELECT COUNT(*) FROM ways
            WHERE navigation_allowed != 0
        """).fetchone()[0] == 0

        with closing(connect(source)) as db:

            assert db.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0] == "ok"

            assert count(db,"trails") == ways

            assert db.execute("""
                SELECT COUNT(*) FROM trails
                WHERE region != ?
            """,(region,)).fetchone()[0] == 0

            assert db.execute("""
                SELECT COUNT(*) FROM trails
                WHERE navigation_allowed != 0
            """).fetchone()[0] == 0

            named = db.execute("""
                SELECT COUNT(*) FROM trails
                WHERE name IS NOT NULL AND name != ''
            """).fetchone()[0]

            trailheads = count(db,"trailheads")
            relations = count(db,"route_relations")

            route_reports = []

            for osm_id,tags,members in db.execute("""
                SELECT osm_id,tags,members
                FROM route_relations
            """):

                tags = json.loads(tags)
                members = json.loads(members)

                way_ids = [
                    m["ref"] for m in members
                    if m["type"] in ("w","way")
                ]

                missing = [
                    way_id for way_id in way_ids
                    if db.execute(
                        "SELECT 1 FROM trails WHERE osm_id=?",
                        (way_id,)
                    ).fetchone() is None
                ]

                route_reports.append({
                    "osm_id":osm_id,
                    "name":tags.get("name"),
                    "source_url":
                        f"https://www.openstreetmap.org/relation/{osm_id}",
                    "way_members":len(way_ids),
                    "missing_way_members":len(missing),
                    "way_members_present":
                        bool(way_ids) and not missing,
                    "navigation_allowed":False,
                    "status":"pending_review"
                })

    result = {
        "region":region,
        "name":name,
        "trail_database":source.name,
        "network_database":network.name,
        "ways":ways,
        "nodes":nodes,
        "edges":edges,
        "named_ways":named,
        "mapped_trailheads":trailheads,
        "route_relations":relations,
        "route_reports":route_reports,
        "navigation_allowed":False,
        "automatic_publication":False,
        "status":"PASS"
    }

    print("\n===== REGION:",name.upper(),"=====")

    for key,value in result.items():
        if key != "route_reports":
            print(key.upper()+":",value)

    for route in route_reports:
        print("ROUTE CANDIDATE:",route)

    return result

results = [
    inspect_region(region,name)
    for region,name in REGIONS.items()
]

registry = {
    "version":7,
    "updated_at":datetime.now(timezone.utc).isoformat(),
    "source":"OpenStreetMap / Geofabrik",
    "license":"ODbL",
    "attribution":"OpenStreetMap contributors",
    "regions":results,
    "total_ways":sum(r["ways"] for r in results),
    "total_nodes":sum(r["nodes"] for r in results),
    "total_edges":sum(r["edges"] for r in results),
    "total_trailheads":sum(
        r["mapped_trailheads"] for r in results
    ),
    "total_route_relations":sum(
        r["route_relations"] for r in results
    ),
    "navigation_approved":0,
    "automatic_publication":False
}

assert len(results)==4

output = ROOT / "trail-registry-v7.json"
temporary = output.with_suffix(".tmp")

temporary.write_text(
    json.dumps(registry,ensure_ascii=False,indent=2)
)

temporary.replace(output)

print("\n===== UNIFIED TRAIL ENGINE V7 =====")

for key,value in registry.items():
    if key.startswith("total_"):
        print(key.upper()+":",value)

print("REGIONAL DATABASES: 4/4 PASS")
print("REGION ASSIGNMENT: PASS")
print("DATABASE INTEGRITY: PASS")
print("PUBLICATION SAFETY: PASS")
print("REGISTRY:",output)
print("NAVIGATION APPROVED: 0")
