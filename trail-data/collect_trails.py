import json
import ssl
import certifi
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent

REGIONS = {
    "iq": (36.60, 44.70, 36.85, 44.95),
    "ir": (35.15, 46.10, 35.40, 46.35),
    "tr": (37.40, 43.80, 37.65, 44.05),
    "sy": (36.45, 36.80, 36.70, 37.05)
}

report = []

for region, bounds in REGIONS.items():
    print("\n===== REGION:", region, "=====", flush=True)

    box = ",".join(map(str, bounds))

    query = (
        '[out:json][timeout:40];'
        '('
        'relation["route"~"^(hiking|foot)$"](' + box + ');'
        'way["highway"~"^(path|footway)$"]'
        '(' + box + ');'
        'node["highway"="trailhead"](' + box + ');'
        ');out geom;'
    )

    try:
        request = Request(
            "https://overpass-api.de/api/interpreter",
            data=urlencode({"data": query}).encode(),
            headers={
                "User-Agent": "KurdWay-Trail-Research/1.0"
            }
        )

        with urlopen(
            request,
            timeout=60,
            context=ssl.create_default_context(
                cafile=certifi.where()
            )
        ) as response:
            raw = response.read(20 * 1024 * 1024 + 1)

        if len(raw) > 20 * 1024 * 1024:
            raise ValueError("Response too large")

        data = json.loads(raw)

        if data.get("remark"):
            raise ValueError("Incomplete source response")

        elements = data.get("elements")

        if not isinstance(elements, list):
            raise ValueError("Invalid source data")

        result = {
            "region": region,
            "source": "OpenStreetMap",
            "license": "ODbL",
            "retrieved_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "verification": "unverified",
            "navigation_verified": False,
            "elements": elements
        }

        stamp = time.time_ns()
        path = ROOT / "sources" / f"{region}-{stamp}.json"

        path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2)
        )

        print("CANDIDATES:", len(elements))
        print("SAVED:", path)

        report.append({
            "region": region,
            "candidates": len(elements),
            "status": "COLLECTED",
            "navigation_verified": False
        })

    except Exception as exc:
        print("ERROR:", exc)
        report.append({
            "region": region,
            "status": "FAILED",
            "error": str(exc)
        })

    time.sleep(15)

path = ROOT / "reports" / f"collection-{time.time_ns()}.json"

path.write_text(
    json.dumps(report, indent=2, ensure_ascii=False)
)

print("\n===== TRAIL COLLECTION REPORT =====")
print(json.dumps(report, indent=2))
print("REPORT:", path)
