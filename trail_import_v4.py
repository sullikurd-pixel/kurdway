"""KurdWay internal OSM trail database."""

import osmium
import sqlite3
import json
import hashlib

from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
from trail_geometry import inspect_geometry

ROOT = Path.home() / "KURDWAY" / "osm-data"
SOURCE = ROOT / "rojhelat-trails.osm.pbf"

STAMP = datetime.now(timezone.utc).strftime(
    "%Y%m%d-%H%M%S-%f"
)

OUTPUT = ROOT / f"rojhelat-trails-{STAMP}.sqlite3"
TEMP = OUTPUT.with_suffix(".tmp")

ALLOWED = {"path", "footway", "track", "steps"}
COUNTS = Counter()

db = sqlite3.connect(TEMP)

db.executescript("""
CREATE TABLE trails (
    osm_id INTEGER PRIMARY KEY,
    region TEXT NOT NULL,
    name TEXT,
    highway TEXT,
    distance_m REAL NOT NULL,
    node_ids TEXT NOT NULL,
    geometry TEXT NOT NULL,
    tags TEXT NOT NULL,
    navigation_allowed INTEGER NOT NULL DEFAULT 0
        CHECK(navigation_allowed=0)
);

CREATE TABLE trailheads (
    osm_id INTEGER PRIMARY KEY,
    longitude REAL,
    latitude REAL,
    tags TEXT,
    verified INTEGER NOT NULL DEFAULT 0
        CHECK(verified=0)
);

CREATE TABLE route_relations (
    osm_id INTEGER PRIMARY KEY,
    tags TEXT,
    members TEXT,
    navigation_allowed INTEGER NOT NULL DEFAULT 0
        CHECK(navigation_allowed=0)
);

CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value TEXT
);
""")

class Importer(osmium.SimpleHandler):

    def node(self, n):

        if n.tags.get("highway") != "trailhead":
            return

        if not n.location.valid():
            COUNTS["invalid_trailheads"] += 1
            return

        db.execute("""
            INSERT OR REPLACE INTO trailheads
            VALUES (?,?,?,?,0)
        """, (
            n.id,
            n.location.lon,
            n.location.lat,
            json.dumps(dict(n.tags),ensure_ascii=False)
        ))

        COUNTS["mapped_trailheads"] += 1

    def way(self, w):

        tags = dict(w.tags)

        if tags.get("highway") not in ALLOWED:
            return

        try:

            coords = []
            node_ids = []

            for n in w.nodes:

                if not n.location.valid():
                    raise ValueError("Missing node location")

                coords.append([
                    n.location.lon,
                    n.location.lat
                ])

                node_ids.append(n.ref)

            geometry = {
                "type":"LineString",
                "coordinates":coords
            }

            report = inspect_geometry(geometry)

            if report["mapped_distance_m"] <= 0:
                raise ValueError("Invalid distance")

            db.execute("""
                INSERT OR REPLACE INTO trails
                VALUES (?,?,?,?,?,?,?,?,0)
            """, (
                w.id,
                "ir",
                tags.get("name"),
                tags["highway"],
                report["mapped_distance_m"],
                json.dumps(node_ids),
                json.dumps(geometry),
                json.dumps(tags,ensure_ascii=False)
            ))

            COUNTS["trails"] += 1

            if tags.get("name"):
                COUNTS["named_trails"] += 1

            if COUNTS["trails"] % 10000 == 0:
                print(
                    "IMPORTED:", COUNTS["trails"],
                    flush=True
                )

        except (ValueError,TypeError,KeyError):
            COUNTS["rejected"] += 1

    def relation(self, r):

        tags = dict(r.tags)

        if tags.get("route") not in {"hiking","foot"}:
            return

        members = [
            {
                "type":m.type,
                "ref":m.ref,
                "role":m.role
            }
            for m in r.members
        ]

        db.execute("""
            INSERT OR REPLACE INTO route_relations
            VALUES (?,?,?,0)
        """, (
            r.id,
            json.dumps(tags,ensure_ascii=False),
            json.dumps(members)
        ))

        COUNTS["route_relations"] += 1

try:

    print("===== IMPORTING ROJHELAT =====", flush=True)

    Importer().apply_file(
        str(SOURCE),
        locations=True,
        idx="flex_mem"
    )

    metadata = {
        "source":"OpenStreetMap",
        "provider":"Geofabrik",
        "license":"ODbL",
        "attribution":"OpenStreetMap contributors",
        "source_file":SOURCE.name,
        "source_sha256":hashlib.sha256(
            SOURCE.read_bytes()
        ).hexdigest(),
        "imported_at":datetime.now(timezone.utc).isoformat(),
        "verification":"unverified",
        "automatic_publication":"false"
    }

    db.executemany(
        "INSERT INTO metadata VALUES (?,?)",
        metadata.items()
    )

    db.execute("""
        CREATE INDEX idx_trails_name
        ON trails(name)
    """)

    db.execute("""
        CREATE INDEX idx_trails_highway
        ON trails(highway)
    """)

    db.commit()

    assert db.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0] == "ok"

    assert db.execute(
        "SELECT COUNT(*) FROM trails"
    ).fetchone()[0] > 0

    assert db.execute("""
        SELECT COUNT(*) FROM trails
        WHERE navigation_allowed != 0
    """).fetchone()[0] == 0

    print("\n===== IMPORT RESULT =====")

    for key,value in COUNTS.items():
        print(key.upper()+":",value)

    print("\n===== TRAIL CATEGORIES =====")

    for category,count in db.execute("""
        SELECT highway, COUNT(*)
        FROM trails
        GROUP BY highway
    """):
        print(category,count)

    print("DATABASE INTEGRITY: PASS")
    print("NAVIGATION APPROVED: 0")

    db.close()

    TEMP.replace(OUTPUT)

    print("DATABASE:",OUTPUT)
    print("SIZE MB:",round(OUTPUT.stat().st_size/1048576,2))

except BaseException:
    db.close()
    raise
