from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import json

report = Path("QA-BOT/reports") / (
    "TRAIL-LAYERS-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
report.mkdir(parents=True, exist_ok=True)

results = []

layers = {
    "kw-trail-access": "#267cdb",
    "kw-trail-ascent": "#248344",
    "kw-trail-return": "#df902b"
}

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
                "http://127.0.0.1:8782/maps",
                wait_until="domcontentloaded"
            )

            page.wait_for_function(
                """() => typeof map !== 'undefined'
                && map && map.getLayer('kw-trail-return')""",
                timeout=60000
            )

            for ident, color in layers.items():
                result = page.evaluate(
                    """id => ({
                        source: !!map.getSource(id),
                        layer: !!map.getLayer(id),
                        color: map.getPaintProperty(
                            id, 'line-color'
                        )
                    })""",
                    ident
                )

                passed = (
                    result["source"]
                    and result["layer"]
                    and result["color"] == color
                )

                status = "PASS" if passed else "FAIL"

                results.append({
                    "device": device,
                    "layer": ident,
                    "status": status
                })

                print(device, ident, status, flush=True)

        except Exception as e:
            results.append({
                "device": device,
                "status": "FAIL",
                "error": str(e)
            })
            print(device, "FAIL:", e)

        page.screenshot(
            path=str(report / f"{device}.png"),
            full_page=True
        )
        context.close()

    browser.close()

(report / "report.json").write_text(
    json.dumps(results, indent=2)
)

print("===== SMART TRAIL MAP QA =====")
print("PASS:", sum(r["status"] == "PASS" for r in results))
print("FAIL:", sum(r["status"] == "FAIL" for r in results))
print("REPORT:", report)
print("===== FERDIG =====")
