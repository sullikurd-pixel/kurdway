from playwright.sync_api import sync_playwright, expect
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"

report = Path("QA-BOT/reports") / (
    "MOUNTAIN-V10-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)

report.mkdir(parents=True, exist_ok=True)

devices = {
    "Desktop": {"width":1440,"height":900},
    "Mobile": {"width":390,"height":844},
    "Tablet": {"width":820,"height":1180}
}

results = []

feature = {
    "type":"Feature",
    "geometry":{
        "type":"Point",
        "coordinates":[44.8613873,36.7411141]
    },
    "properties":{
        "name":"Halgurd",
        "region":"iq",
        "category":"mountain",
        "osm_type":"node",
        "osm_id":"2486439408",
        "ele":"3607"
    }
}

with sync_playwright() as p:

    browser = p.chromium.launch(headless=True)

    for device, viewport in devices.items():

        context = browser.new_context(
            viewport=viewport,
            service_workers="block"
        )

        try:

            page = context.new_page()

            page.goto(
                BASE + "/maps",
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_function(
                "typeof ready !== 'undefined' && ready"
                " && typeof showProfile === 'function'",
                timeout=60000
            )

            page.locator("#language").select_option("en")

            page.evaluate(
                """f => {
                    openPanel('explorePanel');
                    showProfile(f);
                }""",
                feature
            )

            coverage = page.locator("#kw-mountain-coverage")

            expect(coverage).to_be_visible(timeout=20000)

            expect(coverage).to_contain_text(
                "23", timeout=20000
            )

            expect(coverage).to_contain_text(
                "Not verified hiking routes"
            )

            expect(
                page.locator("#kw-smart-start-button")
            ).to_be_disabled()

            page.screenshot(
                path=str(report / f"{device}.png")
            )

            results.append({
                "device":device,
                "status":"PASS"
            })

            print(device,"PASS",flush=True)

        except Exception as error:

            results.append({
                "device":device,
                "status":"FAIL",
                "error":str(error)
            })

            print(device,"FAIL",str(error),flush=True)

        finally:
            context.close()

    browser.close()

(report / "summary.json").write_text(
    json.dumps(results,indent=2)
)

passed = sum(r["status"]=="PASS" for r in results)

print("===== SMART MOUNTAIN V10 QA =====")
print("TOTAL:",len(results))
print("PASS:",passed)
print("FAIL:",len(results)-passed)
print("REPORT:",report)

raise SystemExit(0 if passed==len(results) else 1)
