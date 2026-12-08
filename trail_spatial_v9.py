"""KurdWay spatial trail index for internal route research."""

import json
import sqlite3

from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone

ROOT = Path.home() / "KURDWAY" / "osm-data"

registry = json.loads(
    (ROOT / "trail-registry-v7.json").read_text()
)

stamp = datetime.now(timezone.utc).strftime(
    "%Y%m%d-%H%M%S-%f"
)

output = ROOT / f"trail-spatial-v9-{stamp}.sqlite3"
temporary = output.with_suffix(".tmp")

db = sqlite3.connect(temporary)

try:

    db.executescript("""
    CREATE TABLE trails (
        id INTEGER PRIMARY KEY,
        region TEXT NOT NULL,
        osm_id INTEGER NOT NULL,
        name TEXT,
        highway TEXT,
        distance_m REAL NOT NULL,
        navigation_allowed INTEGER NOT NULL
            DEFAULT 0 CHECK(navigation_allowed=0),
        UNIQUE(region,osm_id)
    );

    CREATE VIRTUAL TABLE trail_bounds USING rtree(
        id,
        min_lon,max_lon,
        min_lat,max_lat
    );

    CREATE TABLE metadata (
        key TEXT PRIMARY KEY,
        value TEXT
    );
    """)

    total = 0

    for region in registry["regions"]:

        code = region["region"]
        filename = region["trail_database"]

        assert Path(filename).name == filename

        source = ROOT / filename
        assert source.is_file()

        count = 0

        print(
            "\n===== INDEXING:", code.upper(), "=====",
            flush=True
        )

        with closing(sqlite3.connect(
            source.as_uri()+"?mode=ro", uri=True
        )) as src:

            for osm_id,name,highway,length,raw in src.execute("""
                SELECT osm_id,name,highway,
                       distance_m,geometry
                FROM trails
            """):

                coords = json.loads(raw)["coordinates"]

                assert len(coords) >= 2

                longitude = [p[0] for p in coords]
                latitude = [p[1] for p in coords]

                row = db.execute("""
                    INSERT INTO trails
                    (region,osm_id,name,highway,distance_m)
                    VALUES (?,?,?,?,?)
                """,(
                    code,osm_id,name,highway,length
                ))

                db.execute("""
                    INSERT INTO trail_bounds
                    VALUES (?,?,?,?,?)
                """,(
                    row.lastrowid,
                    min(longitude),max(longitude),
                    min(latitude),max(latitude)
                ))

                count += 1

        assert count == region["ways"]

        db.commit()

        total += count

        print("INDEXED:",count)
        print("REGION INDEX: PASS")

    db.execute("""
        CREATE INDEX idx_trails_region
        ON trails(region)
    """)

    db.executemany(
        "INSERT INTO metadata VALUES (?,?)",
        [
            ("source","OpenStreetMap / Geofabrik"),
            ("license","ODbL"),
            ("attribution","OpenStreetMap contributors"),
            ("verification","unverified"),
            ("navigation_allowed","false"),
            ("automatic_publication","false"),
            ("purpose","internal_spatial_search")
        ]
    )

    db.commit()

    print("\n===== SPATIAL INDEX QA =====")

    assert db.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0] == "ok"

    assert db.execute("""
        SELECT COUNT(*) FROM trails
    """).fetchone()[0] == total

    assert db.execute("""
        SELECT COUNT(*) FROM trail_bounds
    """).fetchone()[0] == total

    assert db.execute("""
        SELECT COUNT(*) FROM trails
        WHERE navigation_allowed != 0
    """).fetchone()[0] == 0

    assert total == registry["total_ways"]

    print("DATABASE INTEGRITY: PASS")
    print("SPATIAL COVERAGE: PASS")
    print("PUBLICATION SAFETY: PASS")
    print("INDEXED TRAILS:",total)

finally:
    db.close()

temporary.replace(output)

pointer = ROOT / "active-spatial-index.json"
pending = pointer.with_suffix(".tmp")

pending.write_text(json.dumps({
    "database":output.name,
    "version":9,
    "navigation_allowed":False
},indent=2))

pending.replace(pointer)

print("DATABASE:",output)
print("SIZE MB:",round(output.stat().st_size/1048576,2))
print("NAVIGATION APPROVED: 0")
