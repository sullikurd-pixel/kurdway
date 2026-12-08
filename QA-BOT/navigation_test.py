from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"
REPORT = Path("QA-BOT/reports") / (
    "NAVIGATION-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
REPORT.mkdir(parents=True, exist_ok=True)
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
            geolocation={
                "latitude": 36.1911,
                "longitude": 44.0092,
                "accuracy": 10
            },
            permissions=["geolocation"],
            has_touch=device != "Desktop"
        )

        page = context.new_page()
        page.set_default_timeout(15000)

        def check(name, action):
            try:
                action()
                status = "PASS"
                error = ""
            except Exception as e:
                status = "FAIL"
                error = str(e)
                try:
                    page.screenshot(
                        path=str(REPORT / f"{device}-{len(results)}.png")
                    )
                except Exception:
                    pass

            results.append({
                "device": device,
                "test": name,
                "status": status,
                "error": error
            })
            print(device, status, name, error, flush=True)

        def route_test(gps=False):
            page.goto(BASE + "/maps", wait_until="domcontentloaded")
            page.locator("#routeActivity").select_option("hiking")

            if not page.locator("#routeFrom").is_visible():
                page.locator("#quickPlan").click()

            if gps:
                page.locator("#gpsFrom").click()
                page.wait_for_function(
                    "document.getElementById('routeFrom').value === 'My location'"
                )
            else:
                page.locator("#routeFrom").fill("36.1911, 44.0092")

            with page.expect_response(
                lambda r: "/api/routes/plan" in r.url
                and r.request.method == "POST",
                timeout=35000
            ) as response:
                page.locator("#routeTo").fill("36.1950, 44.0150")

            res = response.value
            assert res.status == 200, res.text()
            data = res.json()

            assert data["distance_m"] > 0
            assert data["duration_s"] > 0
            assert data["geometry"]["type"] == "MultiLineString"

            page.wait_for_function(
                """!document.getElementById('followRoute').hidden
                && !document.getElementById('followRoute').disabled"""
            )

            page.wait_for_function(
                """typeof map !== 'undefined' && map &&
                map.getSource('kw-planned-route') &&
                map.getLayer('kw-planned-route-line')""",
                timeout=30000
            )

            print("DISTANCE:", data["distance_m"], "m")
            print("DURATION:", data["duration_s"], "s")

        def return_test():
            route_test()

            with page.expect_response(
                lambda r: "/api/routes/plan" in r.url
                and r.request.method == "POST",
                timeout=35000
            ) as response:
                page.locator("#calculateReturn").click()

            res = response.value
            assert res.status == 200, res.text()
            points = res.request.post_data_json["points"]
            assert abs(points[0]["lat"] - 36.1950) < 0.00001
            assert abs(points[-1]["lat"] - 36.1911) < 0.00001
            assert res.json()["distance_m"] > 0

        check("Automatic A-to-B route", route_test)
        check("GPS origin route", lambda: route_test(True))
        check("Return route", return_test)

        context.close()

    browser.close()

(REPORT / "report.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False)
)

print("\n===== NAVIGATION QA =====")
print("TOTAL:", len(results))
print("PASS:", sum(r["status"] == "PASS" for r in results))
print("FAIL:", sum(r["status"] == "FAIL" for r in results))
print("REPORT:", REPORT)
