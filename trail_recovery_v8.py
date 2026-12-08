"""KurdWay original OSM route recovery."""

import json
import osmium
import sqlite3
import subprocess
import tempfile

from pathlib import Path
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone

ROOT = Path.home() / "KURDWAY" / "osm-data"

registry = json.loads(
    (ROOT / "trail-registry-v7.json").read_text()
)

COUNTRIES = {
    "ir": "iran.osm.pbf",
    "iq": "basur-country.osm.pbf",
    "tr": "bakur-country.osm.pbf",
    "sy": "rojava-country.osm.pbf"
}

OUTPUT = ROOT / "route-recovery"
OUTPUT.mkdir(exist_ok=True)

class RouteInspector(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()
        self.nodes = set()
        self.ways = {}
        self.relations = {}

    def node(self, n):
        self.nodes.add(n.id)

    def way(self, w):
        self.ways[w.id] = {
            "tags": dict(w.tags),
            "nodes": [n.ref for n in w.nodes]
        }

    def relation(self, r):
        self.relations[r.id] = {
            "tags": dict(r.tags),
            "members": [
                {
                    "type": m.type,
                    "ref": m.ref,
                    "role": m.role
                }
                for m in r.members
            ]
        }

reports = []

for region in registry["regions"]:

    code = region["region"]
    source = ROOT / COUNTRIES[code]

    assert source.is_file()

    database = ROOT / region["trail_database"]

    with closing(sqlite3.connect(
        database.as_uri()+"?mode=ro", uri=True
    )) as db:

        routes = list(db.execute(
            "SELECT osm_id FROM route_relations"
        ))

    print("\n===== REGION:", code.upper(), "=====")

    for (route_id,) in routes:

        print("RECOVERING:", route_id, flush=True)

        with tempfile.TemporaryDirectory(
            dir=OUTPUT
        ) as directory:

            pbf = Path(directory) / "route.osm.pbf"

            subprocess.run([
                "osmium", "getid", "-r",
                str(source),
                f"r{route_id}",
                "-o", str(pbf)
            ], check=True)

            inspector = RouteInspector()
            inspector.apply_file(str(pbf))

            relation = inspector.relations.get(route_id)

            if relation is None:
                reports.append({
                    "region": code,
                    "osm_id": route_id,
                    "status": "BLOCKED",
                    "reason": "Missing source relation",
                    "navigation_allowed": False
                })
                continue

            missing = []

            objects = {
                "n": inspector.nodes,
                "w": inspector.ways,
                "r": inspector.relations
            }

            for rid, item in inspector.relations.items():

                for member in item["members"]:

                    if member["ref"] not in objects.get(
                        member["type"], ()
                    ):
                        missing.append({
                            "relation": rid,
                            **member
                        })

            missing_nodes = sum(
                node not in inspector.nodes
                for way in inspector.ways.values()
                for node in way["nodes"]
            )

            highway_types = Counter(
                w["tags"].get("highway", "unknown")
                for w in inspector.ways.values()
            )

            complete = (
                bool(inspector.ways)
                and not missing
                and missing_nodes == 0
            )

            report = {
                "region": code,
                "osm_id": route_id,
                "name": relation["tags"].get("name"),
                "tags": relation["tags"],
                "source": "OpenStreetMap / Geofabrik",
                "license": "ODbL",
                "source_url":
                    f"https://www.openstreetmap.org/relation/{route_id}",
                "recovered_ways": len(inspector.ways),
                "recovered_nodes": len(inspector.nodes),
                "highway_types": dict(highway_types),
                "missing_members": missing,
                "missing_node_references": missing_nodes,
                "references_complete": complete,
                "trailhead_verified": False,
                "return_verified": False,
                "safety_verified": False,
                "navigation_allowed": False,
                "automatic_publication": False,
                "status": (
                    "TECHNICAL_REVIEW"
                    if complete else "BLOCKED"
                )
            }

            reports.append(report)

            destination = OUTPUT / (
                f"{code}-{route_id}.json"
            )

            temporary = destination.with_suffix(".tmp")

            temporary.write_text(
                json.dumps(
                    report,
                    ensure_ascii=False,
                    indent=2
                )
            )

            temporary.replace(destination)

            print("NAME:", report["name"])
            print("RECOVERED WAYS:",
                  report["recovered_ways"])
            print("RECOVERED NODES:",
                  report["recovered_nodes"])
            print("HIGHWAY TYPES:",
                  report["highway_types"])
            print("MISSING MEMBERS:", len(missing))
            print("MISSING NODES:", missing_nodes)
            print("STATUS:", report["status"])

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%d-%H%M%S"
)

summary = OUTPUT / f"recovery-report-{stamp}.json"

summary.write_text(
    json.dumps(reports, ensure_ascii=False, indent=2)
)

assert all(
    r["navigation_allowed"] is False
    for r in reports
)

print("\n===== SMART TRAIL RECOVERY V8 =====")
print("ROUTES ANALYSED:", len(reports))
print("COMPLETE REFERENCES:", sum(
    r.get("references_complete") is True
    for r in reports
))
print("BLOCKED:", sum(
    r["status"] == "BLOCKED"
    for r in reports
))
print("NAVIGATION APPROVED: 0")
print("REPORT:", summary)
