from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8793"
REPORT = Path("QA-BOT/reports") / (
    "FUNCTIONAL-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
REPORT.mkdir(parents=True, exist_ok=True)
results = []

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)

    for device, size in [
        ("Desktop", {"width": 1440, "height": 900}),
        ("Mobile", {"width": 390, "height": 844}),
        ("Tablet", {"width": 768, "height": 1024})
    ]:
        context = browser.new_context(
            viewport=size,
            geolocation={
                "latitude": 59.9139,
                "longitude": 10.7522,
                "accuracy": 10
            },
            permissions=["geolocation"],
            has_touch=device != "Desktop"
        )

        page = context.new_page()
        page.set_default_timeout(10000)

        def check(name, action):
            try:
                action()
                status = "PASS"
                error = ""
            except Exception as e:
                status = "FAIL"
                error = str(e)
                page.screenshot(
                    path=str(REPORT / f"{device}-{len(results)}.png")
                )

            results.append({
                "device": device,
                "test": name,
                "status": status,
                "error": error
            })
            print(device, status, name, error, flush=True)

        def open_page(path):
            response = page.goto(
                BASE + path,
                wait_until="domcontentloaded"
            )
            assert response and response.status == 200

        def link_test(label, destination):
            open_page("/")
            page.get_by_role("link", name=label, exact=True).first.click()
            page.wait_for_url(BASE + destination)

        def panel_test(selector):
            open_page("/maps")
            button = page.locator(selector)
            button.wait_for(state="visible")
            before = page.locator("body").inner_text()
            button.click()
            page.wait_for_timeout(700)
            after = page.locator("body").inner_text()
            assert before != after, "No visible text change after click"

        def language_test():
            open_page("/maps")
            language = page.locator("#language")
            before = page.locator("body").inner_text()
            language.select_option(label="سۆرانی")
            page.wait_for_timeout(700)
            assert page.locator("body").inner_text() != before

        def image_test():
            open_page("/")
            page.wait_for_timeout(2000)
            assert "Regional photograph unavailable" not in (
                page.locator("body").inner_text()
            ), "Regional image unavailable"

        check("Regional images", image_test)
        check("Menu", lambda: link_test("Menu", "/#tools"))
        check("Explore", lambda: link_test("Explore Now", "/#explore"))
        check("Tracks", lambda: link_test("Tracks", "/maps"))
        check("Profile", lambda: link_test("Profile", "/account"))

        for selector in [
            "#openExplore",
            "#openLayers",
            "#openPlan",
            "#openGPS",
            "#quickPlan"
        ]:
            check(selector, lambda s=selector: panel_test(s))

        check("Sorani language", language_test)

        context.close()

    browser.close()

(REPORT / "report.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False)
)

print("\n===== FUNCTIONAL QA RESULT =====")
print("TOTAL:", len(results))
print("PASS:", sum(r["status"] == "PASS" for r in results))
print("FAIL:", sum(r["status"] == "FAIL" for r in results))
print("REPORT:", REPORT)
