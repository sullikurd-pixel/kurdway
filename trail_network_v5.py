"""KurdWay internal trail connectivity index."""

import json
import sqlite3

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from trail_geometry import distance

ROOT = Path.home() / "KURDWAY" / "osm-data"

SOURCE = ROOT / "rojhelat-trails-20261207-203845-707181.sqlite3"

assert SOURCE.is_file(), "Source database missing"

STAMP = datetime.now(timezone.utc).strftime(
    "%Y%m%d-%H%M%S-%f"
)

OUTPUT = ROOT / f"rojhelat-network-{STAMP}.sqlite3"
TEMP = OUTPUT.with_suffix(".tmp")

source = sqlite3.connect(
    SOURCE.as_uri() + "?mode=ro", uri=True
)

db = sqlite3.connect(TEMP)

db.executescript("""
CREATE TABLE nodes (
    id INTEGER PRIMARY KEY,
    longitude REAL NOT NULL,
    latitude REAL NOT NULL
);

CREATE TABLE edges (
    way_id INTEGER NOT NULL,
    segment INTEGER NOT NULL,
    from_node INTEGER NOT NULL,
    to_node INTEGER NOT NULL,
    distance_m REAL NOT NULL CHECK(distance_m > 0),
    PRIMARY KEY(way_id,segment)
);

CREATE TABLE ways (
    osm_id INTEGER PRIMARY KEY,
    tags TEXT NOT NULL,
    navigation_allowed INTEGER NOT NULL DEFAULT 0
        CHECK(navigation_allowed=0)
);

CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value TEXT
);
""")

counts = Counter()

print("===== BUILD TRAIL NETWORK =====", flush=True)

try:

    for way_id, raw_ids, raw_geo, tags in source.execute("""
        SELECT osm_id,node_ids,geometry,tags
        FROM trails
    """):

        ids = json.loads(raw_ids)
        coords = json.loads(raw_geo)["coordinates"]

        assert len(ids) == len(coords)
        assert len(ids) >= 2

        db.execute(
            "INSERT INTO ways VALUES (?,?,0)",
            (way_id,tags)
        )

        for node, point in zip(ids,coords):

            db.execute("""
                INSERT OR IGNORE INTO nodes
                VALUES (?,?,?)
            """,(node,point[0],point[1]))

        for i in range(len(ids)-1):

            length = distance(coords[i],coords[i+1])

            if ids[i] == ids[i+1] or length <= 0:
                counts["zero_length_skipped"] += 1
                continue

            db.execute("""
                INSERT INTO edges VALUES (?,?,?,?,?)
            """,(
                way_id,i,ids[i],ids[i+1],length
            ))

            counts["edges"] += 1

        counts["ways"] += 1

        if counts["ways"] % 5000 == 0:
            print("PROCESSED:",counts["ways"],flush=True)

    db.executescript("""
        CREATE INDEX idx_edges_from ON edges(from_node);
        CREATE INDEX idx_edges_to ON edges(to_node);
    """)

    db.executemany(
        "INSERT INTO metadata VALUES (?,?)",
        [
            ("source","OpenStreetMap / Geofabrik"),
            ("license","ODbL"),
            ("source_database",SOURCE.name),
            ("verification","unverified"),
            ("navigation_allowed","false"),
            ("automatic_publication","false"),
            ("purpose","internal_connectivity_analysis")
        ]
    )

    db.commit()

    print("\n===== NETWORK QUALITY CONTROL =====")

    assert db.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0] == "ok"

    print("DATABASE INTEGRITY: PASS")

    expected = source.execute(
        "SELECT COUNT(*) FROM trails"
    ).fetchone()[0]

    assert counts["ways"] == expected

    print("WAY IMPORT: PASS")

    missing = db.execute("""
        SELECT COUNT(*)
        FROM edges e
        LEFT JOIN nodes a ON a.id=e.from_node
        LEFT JOIN nodes b ON b.id=e.to_node
        WHERE a.id IS NULL OR b.id IS NULL
    """).fetchone()[0]

    assert missing == 0

    print("NODE REFERENCES: PASS")

    assert db.execute("""
        SELECT COUNT(*) FROM ways
        WHERE navigation_allowed != 0
    """).fetchone()[0] == 0

    print("PUBLICATION SAFETY: PASS")

    nodes = db.execute(
        "SELECT COUNT(*) FROM nodes"
    ).fetchone()[0]

    junctions = db.execute("""
        SELECT COUNT(*) FROM (
            SELECT node FROM (
                SELECT from_node AS node FROM edges
                UNION ALL
                SELECT to_node AS node FROM edges
            )
            GROUP BY node
            HAVING COUNT(*) >= 3
        )
    """).fetchone()[0]

    assert counts["edges"] > 0

    print("\n===== TRAIL NETWORK RESULT =====")
    print("WAYS:",counts["ways"])
    print("UNIQUE NODES:",nodes)
    print("NETWORK EDGES:",counts["edges"])
    print("POTENTIAL JUNCTIONS:",junctions)
    print("SKIPPED ZERO LENGTH:",
          counts["zero_length_skipped"])

    print("NAVIGATION APPROVED: 0")

    db.close()
    source.close()

    TEMP.replace(OUTPUT)

    print("NETWORK DATABASE:",OUTPUT)
    print("SIZE MB:",round(
        OUTPUT.stat().st_size/1048576,2
    ))

except BaseException:
    db.close()
    source.close()
    raise
