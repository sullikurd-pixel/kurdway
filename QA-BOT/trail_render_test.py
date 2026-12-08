from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime

report = Path("QA-BOT/reports") / (
    "TRAIL-RENDER-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)
report.mkdir(parents=True, exist_ok=True)

passed = 0
failed = 0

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

            page.evaluate("""() => {
                const lines = {
                    'kw-trail-access': [[10,60],[10.01,60.01]],
                    'kw-trail-ascent': [[10.01,60.01],[10.02,60.03]],
                    'kw-trail-return': [[10.02,60.03],[10.03,60.02],[10.01,60.01]]
                };

                for(const [id, coordinates] of Object.entries(lines)){
                    map.getSource(id).setData({
                        type:'Feature',
                        properties:{test_only:true},
                        geometry:{
                            type:'LineString',
                            coordinates
                        }
                    });
                }

                map.jumpTo({
                    center:[10.015,60.015],
                    zoom:12
                });

                const label = document.createElement('div');
                label.textContent = 'QA TEST ONLY - NOT A REAL ROUTE';
                label.style.cssText =
                    'position:fixed;top:80px;left:10px;z-index:99999;background:white;color:red;padding:10px';
                document.body.append(label);
            }""")

            for ident in [
                "kw-trail-access",
                "kw-trail-ascent",
                "kw-trail-return"
            ]:
                page.wait_for_function(
                    """id => map.queryRenderedFeatures(
                        {layers:[id]}
                    ).length > 0""",
                    arg=ident,
                    timeout=20000
                )
                print(device, ident, "RENDER PASS")
                passed += 1

            page.screenshot(
                path=str(report / f"{device}.png")
            )

        except Exception as e:
            print(device, "FAIL:", e)
            failed += 1

        context.close()

    browser.close()

print("===== TRAIL RENDER QA =====")
print("PASS:", passed)
print("FAIL:", failed)
print("REPORT:", report)
print("===== FERDIG =====")
