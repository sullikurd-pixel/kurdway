from playwright.sync_api import sync_playwright, expect
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"
REPORT = Path("QA-BOT/reports") / (
    "SMART-TRAIL-" + datetime.now().strftime("%Y%m%d-%H%M%S")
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
            has_touch=device != "Desktop"
        )

        page = context.new_page()
        page.set_default_timeout(30000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        try:
            page.goto(BASE + "/#explore",
                      wait_until="domcontentloaded")

            page.locator("#region").select_option("iq")
            page.locator("#category").select_option("mountain")
            page.locator("#query").fill("Halgurd")

            mountain = page.locator("#results").get_by_text(
                "Hallgurd mountain", exact=False
            ).first

            expect(mountain).to_be_visible()
            mountain.click()

            info = page.locator("#kw-smart-trail")

            expect(info).to_be_visible()
            expect(info).to_contain_text("Halgurd Southeast")
            expect(info).to_contain_text("3.64 km")
            expect(info).to_contain_text("Navigation unavailable")
            expect(info).to_contain_text("landmine")
            expect(info).to_contain_text("OpenStreetMap")

            assert not errors, errors

            print(device, "PASS Smart Trail", flush=True)

            results.append({
                "device": device,
                "status": "PASS"
            })

        except Exception as e:
            print(device, "FAIL", str(e), flush=True)
            results.append({
                "device": device,
                "status": "FAIL",
                "error": str(e),
                "javascript_errors": errors
            })

        page.screenshot(
            path=str(REPORT / f"{device}.png"),
            full_page=True
        )

        context.close()

    browser.close()

(REPORT / "report.json").write_text(
    json.dumps(results, indent=2)
)

print("\n===== SMART TRAIL QA =====")
print("TOTAL:", len(results))
print("PASS:", sum(r["status"] == "PASS" for r in results))
print("FAIL:", sum(r["status"] == "FAIL" for r in results))
print("REPORT:", REPORT)
print("===== FERDIG =====")
