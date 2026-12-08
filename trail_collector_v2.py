import json
import ssl
import time
import certifi

from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode

ROOT = Path("trail-data")
CTX = ssl.create_default_context(cafile=certifi.where())

SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter"
]

# Limited geographic samples, not complete regional coverage.
AREAS = [
    ("ir", "hawraman", (35.15,46.10,35.40,46.35)),
    ("sy", "afrin", (36.45,36.80,36.70,37.05)),
    ("iq", "halgurd", (36.60,44.70,36.85,44.95)),
    ("tr", "hakkari", (37.40,43.80,37.65,44.05))
]

def collect(region, area, bounds):

    box = ",".join(map(str,bounds))

    query = f"""
    [out:json][timeout:60];
    (
      way["highway"~"^(path|footway|track|steps)$"]({box});
      relation["route"~"^(hiking|foot)$"]({box});
      node["highway"="trailhead"]({box});
      node["tourism"="information"]["information"="guidepost"]({box});
    );
    out geom;
    """

    for server in SERVERS:

        try:
            print("COLLECTING:", region, area, server,
                  flush=True)

            request = Request(
                server,
                data=urlencode({"data":query}).encode(),
                headers={
                    "User-Agent":"KurdWay-Research/2.0",
                    "Content-Type":
                        "application/x-www-form-urlencoded"
                }
            )

            with urlopen(
                request, timeout=90, context=CTX
            ) as response:
                raw = response.read(20*1024*1024+1)

            if len(raw)>20*1024*1024:
                raise ValueError("Response too large")

            data = json.loads(raw)

            if data.get("remark"):
                raise ValueError(data["remark"])

            elements = data["elements"]

            if not isinstance(elements,list):
                raise ValueError("Invalid source data")

            stamp = datetime.now(timezone.utc)

            output = ROOT/"sources"/(
                f"{region}-{area}-v2-"
                +stamp.strftime("%Y%m%d-%H%M%S-%f")
                +".json"
            )

            result = {
                "region":region,
                "area":area,
                "source":"OpenStreetMap",
                "source_endpoint":server,
                "license":"ODbL",
                "retrieved_at":stamp.isoformat(),
                "verification":"unverified",
                "navigation_verified":False,
                "automatic_publication":False,
                "elements":elements
            }

            temporary = output.with_suffix(".tmp")

            temporary.write_text(
                json.dumps(result,ensure_ascii=False)
            )

            temporary.replace(output)

            counts = {
                kind:sum(
                    e.get("type")==kind for e in elements
                )
                for kind in ("way","relation","node")
            }

            print("PASS:", region, area, counts, flush=True)

            return {
                "region":region,
                "area":area,
                "status":"PASS",
                "counts":counts
            }

        except Exception as error:

            print("SOURCE ERROR:", str(error), flush=True)
            time.sleep(20)

    return {
        "region":region,
        "area":area,
        "status":"BLOCKED"
    }

results = []

for region, area, bounds in AREAS:

    results.append(collect(region,area,bounds))
    time.sleep(20)

report = ROOT/"reports"/(
    "collector-v2-"+
    datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    +".json"
)

report.write_text(
    json.dumps(results,indent=2,ensure_ascii=False)
)

print("===== COLLECTOR RESULT =====")
print("PASS:",sum(r["status"]=="PASS" for r in results))
print("BLOCKED:",sum(r["status"]=="BLOCKED" for r in results))
print("REPORT:",report)
print("NAVIGATION APPROVED: 0")
