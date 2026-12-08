from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8793"

REPORT = Path("QA-BOT/reports") / datetime.now().strftime("%Y%m%d-%H%M%S")
REPORT.mkdir(parents=True, exist_ok=True)

results = []

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)

    for device, viewport in [
        ("Desktop", {"width": 1440, "height": 900}),
        ("Mobile", {"width": 390, "height": 844}),
        ("Tablet", {"width": 768, "height": 1024})
    ]:
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        errors = []

        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: errors.append(
            f"REQUEST FAILED: {r.url} {r.failure}"
        ))

        for path in ["/", "/maps", "/account", "/admin"]:
            errors.clear()
            name = device + "-" + (path.strip("/") or "home")

            try:
                response = page.goto(
                    BASE + path,
                    wait_until="domcontentloaded",
                    timeout=30000
                )
                page.wait_for_timeout(1500)

                controls = page.locator(
                    "button, a, input, select"
                ).evaluate_all("""
                    es => es.filter(e => e.getClientRects().length)
                    .map(e => ({
                        tag: e.tagName,
                        text: e.innerText || e.getAttribute('aria-label') || '',
                        id: e.id,
                        href: e.getAttribute('href'),
                        disabled: !!e.disabled
                    }))
                """)

                status = response.status if response else 0

                result = {
                    "device": device,
                    "page": path,
                    "http": status,
                    "errors": list(errors),
                    "controls": controls,
                    "status": "FAIL" if errors or status >= 400 or not status else "LOADED",
                    "functional_test": "NOT TESTED"
                }

            except Exception as e:
                result = {
                    "device": device,
                    "page": path,
                    "status": "FAIL",
                    "error": str(e)
                }

            try:
                page.screenshot(
                    path=str(REPORT / (name + ".png")),
                    full_page=True,
                    timeout=10000
                )
            except Exception:
                pass

            results.append(result)
            print(name, result["status"], flush=True)

        context.close()

    browser.close()

(REPORT / "report.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False)
)

print("===== QA RAPPORT =====")
print(REPORT)
print("Pages loaded:", sum(r["status"] == "LOADED" for r in results))
print("Failures:", sum(r["status"] == "FAIL" for r in results))
