"""KurdWay internal trail geometry quality control."""

import math
import json
import hashlib

from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent / "trail-data"

def distance(a, b):

    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = math.radians(b[0] - a[0])

    h = (
        math.sin(dlat / 2)**2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2)**2
    )

    return 12742000 * math.asin(
        math.sqrt(min(1, max(0, h)))
    )

def inspect_geometry(data):

    geometry = data.get("geometry", data)

    if geometry["type"] == "LineString":
        lines = [geometry["coordinates"]]

    elif geometry["type"] == "MultiLineString":
        lines = geometry["coordinates"]

    else:
        raise ValueError("Unsupported geometry")

    if not lines:
        raise ValueError("Empty route")

    total = 0
    points = 0
    gaps = []

    for line in lines:

        if len(line) < 2:
            raise ValueError("Incomplete segment")

        for p in line:

            if len(p) not in (2, 3):
                raise ValueError("Invalid point")

            if not all(
                type(v) in (float, int)
                and math.isfinite(v)
                for v in p
            ):
                raise ValueError("Invalid coordinate")

            if abs(p[0]) > 180 or abs(p[1]) > 90:
                raise ValueError("Coordinate out of range")

        points += len(line)

        if points > 100000:
            raise ValueError("Geometry too large")

        total += sum(
            distance(a, b)
            for a, b in zip(line, line[1:])
        )

    for first, second in zip(lines, lines[1:]):

        gap = min(
            distance(a,b)
            for a in (first[0],first[-1])
            for b in (second[0],second[-1])
        )

        gaps.append(round(gap,2))

    return {
        "segments": len(lines),
        "points": points,
        "mapped_distance_m": round(total,2),
        "nearest_endpoint_gaps_m": gaps,
        "geometry_valid": True,
        "trailhead_verified": False,
        "return_verified": False,
        "safety_verified": False,
        "navigation_allowed": False,
        "automatic_publication": False
    }

def audit():

    reports = []

    for path in sorted(
        (ROOT / "geometry").glob("*.geojson")
    ):

        try:

            raw = path.read_bytes()
            data = json.loads(raw)

            report = inspect_geometry(data)

            report["file"] = path.name
            report["sha256"] = hashlib.sha256(raw).hexdigest()
            report["status"] = "TECHNICAL_REVIEW"

            print("\nTRAIL:", path.name)

            for key, value in report.items():
                print(key.upper()+":", value)

        except Exception as error:

            report = {
                "file": path.name,
                "status": "BLOCKED",
                "error": str(error),
                "navigation_allowed": False
            }

            print("BLOCKED:", path.name, error)

        reports.append(report)

    output = ROOT / "reports" / (
        "geometry-" +
        datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        + ".json"
    )

    output.write_text(
        json.dumps(reports,indent=2,ensure_ascii=False)
    )

    print("\n===== GEOMETRY QA =====")
    print("FILES:",len(reports))
    print("VALID:",sum(
        r.get("geometry_valid") is True
        for r in reports
    ))
    print("NAVIGATION APPROVED: 0")
    print("REPORT:",output)

    return reports

if __name__ == "__main__":
    reports = audit()
    raise SystemExit(
        0 if reports and all(
            r.get("geometry_valid") is True
            for r in reports
        ) else 1
    )
