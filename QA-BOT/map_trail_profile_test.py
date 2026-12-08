from playwright.sync_api import sync_playwright, expect
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"

report = Path("QA-BOT/reports") / (
    "MAP-TRAIL-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
report.mkdir(parents=True, exist_ok=True)

results = []

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)

    for device, width, height in [
        ("Desktop", 1440, 900),
        ("Mobile", 390, 844),
        ("Tablet", 768, 1024)
    ]:
        context = browser.new_context(
            viewport={"width": width, "height": height},
            service_workers="block"
        )

        page = context.new_page()

        try:
            page.goto(
                BASE + "/maps",
                wait_until="domcontentloaded"
            )

            page.wait_for_function(
                """() => typeof ready !== 'undefined'
                && ready && typeof showProfile === 'function'""",
                timeout=60000
            )

            with page.expect_response(
                lambda r: "/api/trails/status?" in r.url
            ) as response:
                page.evaluate("""() => {
                    openPanel('explorePanel');
                    showProfile({
                        type: 'Feature',
                        geometry: {
                            type: 'Point',
                            coordinates: [44.8613873,36.7411141]
                        },
                        properties: {
                            name: 'Halgurd',
                            region: 'iq',
                            category: 'mountain',
                            osm_type: 'node',
                            osm_id: '2486439408',
                            ele: '3607'
                        }
                    });
                }""")

            assert response.value.status == 200

            panel = page.locator("#kw-map-trail-profile")

            expect(panel).to_be_visible()
            expect(panel).to_contain_text("Halgurd Southeast")
            expect(panel).to_contain_text("3.64 km")
            expect(panel).to_contain_text("Navigation unavailable")
            expect(panel).to_contain_text("landmine")

            results.append({
                "device": device,
                "status": "PASS"
            })

            print(device, "MAP TRAIL PASS")

        except Exception as e:
            results.append({
                "device": device,
                "status": "FAIL",
                "error": str(e)
            })
            print(device, "FAIL:", e)

        page.screenshot(
            path=str(report / f"{device}.png")
        )

        context.close()

    browser.close()

(report / "report.json").write_text(
    json.dumps(results, indent=2)
)

print("===== MAP TRAIL QA =====")
print("PASS:", sum(r["status"] == "PASS" for r in results))
print("FAIL:", sum(r["status"] == "FAIL" for r in results))
print("REPORT:", report)
print("===== FERDIG =====")
