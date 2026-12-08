from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"

REPORT = Path("QA-BOT/reports") / (
    "GPS-SAFETY-V12-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)

REPORT.mkdir(parents=True, exist_ok=True)

devices = {
    "Desktop":{"width":1440,"height":900},
    "Mobile":{"width":390,"height":844},
    "Tablet":{"width":820,"height":1180}
}

results = []

# Controlled GPS provider, isolated to the QA browser.

mock = """
(() => {
    let next = 0;
    const watches = new Map();

    window.kwGpsMock = {
        watches,

        fix(lon,lat){
            for(const w of [...watches.values()]){
                w.success({
                    coords:{
                        longitude:lon,
                        latitude:lat,
                        accuracy:8
                    },
                    timestamp:Date.now()
                });
            }
        },

        error(code){
            for(const w of [...watches.values()]){
                w.error({code,message:'QA GPS error'});
            }
        }
    };

    Object.defineProperty(
        navigator.geolocation,
        'watchPosition',
        {
            value:(success,error)=>{
                const id=++next;
                watches.set(id,{success,error});
                return id;
            }
        }
    );

    Object.defineProperty(
        navigator.geolocation,
        'clearWatch',
        {
            value:id=>watches.delete(id)
        }
    );
})();
"""

def passed(device,test):
    results.append({
        "device":device,
        "test":test,
        "status":"PASS"
    })
    print(device,test,"PASS",flush=True)

with sync_playwright() as p:

    browser=p.chromium.launch(headless=True)

    for device,viewport in devices.items():

        context=browser.new_context(
            viewport=viewport,
            permissions=["geolocation"],
            service_workers="block"
        )

        context.add_init_script(mock)
        page=context.new_page()

        try:

            page.goto(
                BASE+"/maps",
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_function(
                "typeof ready !== 'undefined' && ready",
                timeout=60000
            )

            page.evaluate("startGPS()")

            page.wait_for_function(
                "gpsWatch !== null"
            )

            page.evaluate(
                "kwGpsMock.fix(44.0092,36.1911)"
            )

            page.wait_for_function(
                "gpsPoints.length === 1"
            )

            page.evaluate("kwGpsMock.error(2)")

            page.wait_for_function(
                "kwGpsRetryTimer !== null"
            )

            assert page.evaluate(
                "gpsPoints.length === 1"
            )

            page.wait_for_function(
                "gpsWatch !== null",
                timeout=10000
            )

            page.evaluate(
                "kwGpsMock.fix(44.0098,36.1915)"
            )

            assert page.evaluate("""
                gpsPoints.length === 2
                && gpsPoints[1].segment >
                   gpsPoints[0].segment
                && kwGpsRetryCount === 0
            """)

            passed(device,"GPS recovery and track preservation")

            page.evaluate("kwGpsMock.error(2)")

            page.wait_for_function(
                "kwGpsRetryTimer !== null"
            )

            assert not page.locator(
                "#gpsPause"
            ).is_disabled()

            page.evaluate(
                "document.getElementById('gpsPause').click()"
            )

            page.wait_for_timeout(4000)

            assert page.evaluate("""
                gpsWatch === null
                && kwGpsRetryTimer === null
                && gpsPoints.length === 2
            """)

            passed(device,"Manual pause cancels recovery")

            page.evaluate("resumeGPS()")

            page.wait_for_function(
                "gpsWatch !== null"
            )

            page.evaluate("kwGpsMock.error(2)")

            page.wait_for_function(
                "kwGpsRetryTimer !== null"
            )

            page.evaluate("stopGPS()")
            page.wait_for_timeout(4000)

            assert page.evaluate("""
                gpsWatch === null
                && kwGpsRetryTimer === null
                && tripEnd !== null
                && gpsPoints.length === 2
            """)

            passed(device,"Manual stop cancels recovery")

            page.evaluate("clearGPS(); startGPS()")

            page.wait_for_function(
                "gpsWatch !== null"
            )

            page.evaluate("kwGpsMock.error(1)")
            page.wait_for_timeout(4000)

            assert page.evaluate("""
                gpsWatch === null
                && kwGpsRetryTimer === null
            """)

            passed(device,"Permission denial blocks retry")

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

(REPORT/"summary.json").write_text(
    json.dumps(results,indent=2)
)

count=sum(r["status"]=="PASS" for r in results)

print("===== GPS RECOVERY SAFETY QA =====")
print("EXPECTED: 12")
print("PASS:",count)
print("FAIL:",sum(r["status"]=="FAIL" for r in results))
print("REPORT:",REPORT)

raise SystemExit(0 if count==len(results)==12 else 1)
