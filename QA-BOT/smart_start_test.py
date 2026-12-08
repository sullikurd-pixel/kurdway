from playwright.sync_api import sync_playwright, expect
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"

REPORT = Path("QA-BOT/reports") / (
    "SMART-START-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)

REPORT.mkdir(parents=True, exist_ok=True)

devices = {
    "Desktop": {"width":1440,"height":900},
    "Mobile": {"width":390,"height":844},
    "Tablet": {"width":820,"height":1180}
}

languages = {
    "en": "START",
    "ckb": "دەستپێکردن",
    "ku": "DEST PÊ BIKE"
}

mountain = {
    "type": "Feature",
    "geometry": {
        "type":"Point",
        "coordinates":[44.8613873,36.7411141]
    },
    "properties":{
        "name":"Halgurd",
        "category":"mountain",
        "region":"iq",
        "osm_type":"node",
        "osm_id":"2486439408",
        "ele":"3607"
    }
}

results = []

with sync_playwright() as p:

    browser = p.chromium.launch(headless=True)

    for device, viewport in devices.items():

        context = browser.new_context(
            viewport=viewport,
            service_workers="block"
        )

        page = context.new_page()

        for language, label in languages.items():

            try:

                page.goto(
                    BASE + "/maps",
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                page.wait_for_function(
                    "typeof showProfile === 'function' && ready",
                    timeout=60000
                )

                page.locator("#language").select_option(language)

                page.evaluate("""
                    f => {
                        openPanel('explorePanel');
                        showProfile(f);
                    }
                """, mountain)

                button = page.locator(
                    "#kw-smart-start-button"
                )

                expect(button).to_be_visible(timeout=15000)
                expect(button).to_be_disabled()
                expect(button).to_have_text(label)

                profile = page.locator("#profile")

                assert profile.get_by_role(
                    "button", name="Directions", exact=True
                ).count() == 0

                assert profile.get_by_role(
                    "button", name="Add to trip plan", exact=True
                ).count() == 0

                page.screenshot(
                    path=str(REPORT / f"{device}-{language}.png")
                )

                result = {
                    "device":device,
                    "language":language,
                    "status":"PASS"
                }

            except Exception as error:

                result = {
                    "device":device,
                    "language":language,
                    "status":"FAIL",
                    "error":str(error)
                }

            results.append(result)

            print(
                device, language,
                result["status"],
                result.get("error",""),
                flush=True
            )

        context.close()

    browser.close()

passed = sum(r["status"]=="PASS" for r in results)
failed = len(results)-passed

(REPORT/"summary.json").write_text(
    json.dumps(results,ensure_ascii=False,indent=2)
)

print("===== SMART START QA =====")
print("TOTAL:",len(results))
print("PASS:",passed)
print("FAIL:",failed)
print("REPORT:",REPORT)

raise SystemExit(1 if failed else 0)
