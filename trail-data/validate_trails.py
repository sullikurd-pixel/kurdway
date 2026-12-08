from pathlib import Path
from datetime import datetime, timezone
import json

root = Path(__file__).resolve().parent
results = []

for path in sorted((root / "candidates").glob("*.json")):

    data = json.loads(path.read_text())

    required = [
        "trailhead_verified",
        "return_verified",
        "safety_verified",
        "navigation_verified"
    ]

    missing = [
        key for key in required
        if data.get(key) is not True
    ]

    if not data.get("source"):
        missing.append("source")

    if not data.get("source_segments"):
        missing.append("source_segments")

    if not data.get("geometry"):
        missing.append("geometry")

    if not data.get("safety_review"):
        missing.append("safety_review")

    result = {
        "id": data["id"],
        "name": data["name"],
        "missing_requirements": missing,
        "hazards": data.get("hazards", []),
        "status": "BLOCKED" if missing else "REVIEW_REQUIRED",
        "navigation_allowed": False,
        "automatic_publication": False
    }

    results.append(result)

    print("\nROUTE:", data["name"])
    print("STATUS:", result["status"])

    for item in missing:
        print("MISSING:", item)

    for hazard in result["hazards"]:
        print("WARNING:", hazard)

report = root / "reports" / (
    "validation-" +
    datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    + ".json"
)

report.write_text(
    json.dumps(results, ensure_ascii=False, indent=2)
)

print("\n===== TRAIL QA =====")
print("CANDIDATES:", len(results))
print("BLOCKED:", sum(r["status"] == "BLOCKED" for r in results))
print("NAVIGATION APPROVED:", 0)
print("REPORT:", report)
print("===== FERDIG =====")
