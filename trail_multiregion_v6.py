"""KurdWay multi-region map import."""

import sys
import shutil
import sqlite3
import subprocess
import hashlib

from pathlib import Path
from datetime import datetime, timezone

ROOT = Path.home() / "KURDWAY" / "osm-data"
ROOT.mkdir(parents=True, exist_ok=True)

REGIONS = [
    (
        "iq", "basur",
        "https://download.geofabrik.de/asia/iraq-latest.osm.pbf",
        "42.0,34.5,46.5,37.5"
    ),
    (
        "sy", "rojava",
        "https://download.geofabrik.de/asia/syria-latest.osm.pbf",
        "36.0,35.5,42.5,37.5"
    ),
    (
        "tr", "bakur",
        "https://download.geofabrik.de/europe/turkey-latest.osm.pbf",
        "38.0,36.5,45.0,40.5"
    )
]

import_template = Path("trail_import_v4.py").read_text()
network_template = Path("trail_network_v5.py").read_text()

def run(*args):
    subprocess.run(
        list(map(str,args)),
        check=True
    )

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def integrity(path):
    with sqlite3.connect(
        path.as_uri()+"?mode=ro", uri=True
    ) as db:
        assert db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

results = []

for region, name, url, bounds in REGIONS:

    print("\n===== REGION:",name.upper(),"=====",flush=True)

    try:

        if shutil.disk_usage(ROOT).free < 6*1024**3:
            raise RuntimeError("Less than 6 GiB free disk space")

        country = ROOT / f"{name}-country.osm.pbf"
        partial = ROOT / f"{name}-country.part"
        extract = ROOT / f"{name}-area.osm.pbf"
        trails = ROOT / f"{name}-trails.osm.pbf"

        if not country.exists():

            run(
                "curl","--fail","--location",
                "--retry","2",
                "--connect-timeout","30",
                "--max-time","1800",
                "--max-filesize","3000000000",
                url,"-o",partial
            )

            run("osmium","fileinfo","-e","-F","pbf",partial)

            partial.replace(country)

        print("SOURCE SHA256:",digest(country),flush=True)

        print("===== REGIONAL EXTRACTION =====",flush=True)

        run(
            "osmium","extract",
            "-b",bounds,
            "-s","complete_ways",
            country,"-o",extract,
            "--overwrite"
        )

        run(
            "osmium","tags-filter",
            extract,
            "w/highway=path,footway,track,steps",
            "r/route=hiking,foot",
            "n/highway=trailhead",
            "-o",trails,
            "--overwrite"
        )

        print("===== IMPORT TRAIL DATABASE =====",flush=True)

        code = import_template.replace(
            "rojhelat",name
        ).replace(
            '"ir",',f'"{region}",'
        )

        assert f'"{region}",' in code
        assert f"{name}-trails.osm.pbf" in code

        script = Path(f"trail_import_{name}.py")
        script.write_text(code)

        existing = set(
            ROOT.glob(f"{name}-trails-*.sqlite3")
        )

        run(sys.executable,"-m","py_compile",script)
        run(sys.executable,"-u",script)

        created = set(
            ROOT.glob(f"{name}-trails-*.sqlite3")
        ) - existing

        assert len(created) == 1

        imported = created.pop()

        integrity(imported)

        print("===== BUILD NETWORK =====",flush=True)

        code = network_template.replace(
            "rojhelat-trails-20261207-203845-707181.sqlite3",
            imported.name
        ).replace(
            "rojhelat-network",f"{name}-network"
        )

        assert imported.name in code

        script = Path(f"trail_network_{name}.py")
        script.write_text(code)

        existing_networks = set(
            ROOT.glob(f"{name}-network-*.sqlite3")
        )

        run(sys.executable,"-m","py_compile",script)
        run(sys.executable,"-u",script)

        created_networks = set(
            ROOT.glob(f"{name}-network-*.sqlite3")
        ) - existing_networks

        assert len(created_networks) == 1

        network = created_networks.pop()

        integrity(network)

        with sqlite3.connect(
            imported.as_uri()+"?mode=ro",uri=True
        ) as db:

            ways = db.execute(
                "SELECT COUNT(*) FROM trails"
            ).fetchone()[0]

            approved = db.execute("""
                SELECT COUNT(*) FROM trails
                WHERE navigation_allowed != 0
            """).fetchone()[0]

            assert ways > 0
            assert approved == 0

        results.append((region,"PASS",ways))

    except Exception as error:

        print("BLOCKED:",region,str(error),flush=True)
        results.append((region,"BLOCKED",0))

print("\n===== MULTI-REGION RESULT =====")

for result in results:
    print(*result)

print("NAVIGATION APPROVED: 0")

raise SystemExit(
    1 if any(r[1]!="PASS" for r in results) else 0
)
