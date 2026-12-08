from pathlib import Path
from datetime import datetime
import subprocess
import sys
import json
import re

root = Path(__file__).resolve().parent.parent

tests = [
    "functional_test.py",
    "navigation_test.py",
    "smart_trail_test.py",
    "trail_layers_test.py",
    "trail_render_test.py",
    "map_trail_profile_test.py"
]

report = root / "QA-BOT/reports" / (
    "MASTER-QA-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)

report.mkdir(parents=True, exist_ok=True)
results = []

for test in tests:
    path = root / "QA-BOT" / test

    print("\n=====", test, "=====", flush=True)

    if not path.exists():
        results.append({
            "test": test,
            "status": "MISSING"
        })
        continue

    try:
        run = subprocess.run(
            [sys.executable, str(path)],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=600
        )

        output = run.stdout + "\n" + run.stderr
        print(output)

        (report / (test + ".log")).write_text(output)

        failures = re.findall(
            r"(?im)^\s*(?:FAIL|Failures)\s*:\s*(\d+)",
            output
        )

        status = "REVIEW_REQUIRED"

        if run.returncode != 0 or any(
            int(n) > 0 for n in failures
        ):
            status = "FAIL"
        elif failures and not re.search(
            r"(?m)\bFAIL\b(?!\s*:\s*0\b)", output
        ):
            status = "PASS"

        results.append({
            "test": test,
            "status": status,
            "returncode": run.returncode
        })

    except subprocess.TimeoutExpired:
        results.append({
            "test": test,
            "status": "TIMEOUT"
        })

(report / "summary.json").write_text(
    json.dumps(results, indent=2)
)

print("\n===== KURDWAY MASTER QA =====")

for result in results:
    print(result["status"], result["test"])

print("REPORT:", report)
print("===== FERDIG =====")

sys.exit(0 if all(
    r["status"] == "PASS" for r in results
) else 1)
