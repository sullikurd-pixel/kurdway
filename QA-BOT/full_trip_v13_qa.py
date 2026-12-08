from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import ast
import json

BASE = "http://127.0.0.1:8782"

REPORT = Path("QA-BOT/reports") / (
    "FULL-TRIP-V13-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)
REPORT.mkdir(parents=True, exist_ok=True)

# Reuse the previously tested GPS simulator.
source = ast.parse(
    Path("QA-BOT/gps_recovery_v12_qa.py").read_text()
)

mock = next(
    ast.literal_eval(n.value)
    for n in source.body
    if isinstance(n, ast.Assign)
    and any(
        isinstance(t, ast.Name) and t.id == "mock"
        for t in n.targets
    )
)

ORIGIN = [44.0092, 36.1911]
TRAILHEAD = [44.0150, 36.1950]
SUMMIT = [44.0180, 36.1990]

trip = {
    "id": "qa-only",
    "name": "QA TEST ONLY",
    "navigation_allowed": True,
    "trailhead": TRAILHEAD,
    "summit": SUMMIT,
    "ascent": {
        "type": "LineString",
        "coordinates": [TRAILHEAD, SUMMIT]
    },
    "return": {
        "type": "LineString",
        "coordinates": [SUMMIT, TRAILHEAD]
    },
    "ascent_m": 600,
    "return_m": 600,
    "total_m": 1200
}

fixture = {
    "region": "iq",
    "mountain_osm_id": 999999999,
    "candidates": [],
    "navigation_allowed": False,
    "automatic_publication": False,
    "mountain_trips": {
        "trips": [trip],
        "navigation_allowed": True,
        "automatic_publication": False
    }
}

mountain = {
    "type": "Feature",
    "geometry": {
        "type": "Point",
        "coordinates": SUMMIT
    },
    "properties": {
        "name": "QA TEST ONLY",
        "region": "iq",
        "category": "mountain",
        "osm_type": "node",
        "osm_id": "999999999",
        "ele": "500"
    }
}

results = []

def passed(device, test):
    results.append({
        "device": device,
        "test": test,
        "status": "PASS"
    })
    print(device, test, "PASS", flush=True)

def fix(page, point):
    page.wait_for_timeout(1200)
    page.evaluate(
        "(p) => kwGpsMock.fix(p[0],p[1])",
        point
    )

def phase(page, expected):
    page.wait_for_function(
        """phase =>
            kwNavigation !== null &&
            kwNavigation.status().phase === phase &&
            document.getElementById(
                'kw-navigation-phase'
            )?.dataset.phase === phase
        """,
        arg=expected,
        timeout=10000
    )

def arrive(page, point):
    for _ in range(3):
        fix(page, point)

with sync_playwright() as p:

    browser = p.chromium.launch(headless=True)

    for device,w,h in [
        ("Desktop",1440,900),
        ("Mobile",390,844),
        ("Tablet",820,1180)
    ]:

        context = browser.new_context(
            viewport={"width":w,"height":h},
            permissions=["geolocation"],
            geolocation={
                "longitude":ORIGIN[0],
                "latitude":ORIGIN[1],
                "accuracy":8
            },
            service_workers="block"
        )

        context.add_init_script(mock)

        page = context.new_page()
        errors = []

        page.on(
            "pageerror",
            lambda error: errors.append(str(error))
        )

        page.route(
            "**/api/trails/status?*mountain_osm_id=999999999*",
            lambda route: route.fulfill(json=fixture)
        )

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

            page.evaluate(
                """f => {
                    openPanel('explorePanel');
                    showProfile(f);
                }""",
                mountain
            )

            page.wait_for_function("""
                !document.getElementById(
                    'kw-smart-start-button'
                )?.disabled
                && !!document.getElementById(
                    'kw-smart-start-button'
                )
            """,timeout=30000)

            page.locator(
                "#kw-smart-start-button"
            ).click()

            page.wait_for_function("""
                kwNavigation !== null &&
                gpsWatch !== null &&
                tripStart !== null
            """,timeout=60000)

            phase(page,"access")
            passed(device,"Smart START and access phase")

            fix(page,ORIGIN)
            phase(page,"access")
            passed(device,"Origin cannot skip trailhead")

            arrive(page,TRAILHEAD)
            phase(page,"ascent")
            passed(device,"Automatic ascent phase")

            arrive(page,SUMMIT)
            phase(page,"return")
            passed(device,"Automatic return phase")

            arrive(page,TRAILHEAD)
            phase(page,"complete")
            passed(device,"Arrival recorded")

            page.evaluate("stopGPS()")

            assert page.evaluate("""
                gpsWatch === null &&
                kwNavigation.status().stopped
            """)

            passed(device,"Navigation stop")

            page.evaluate("clearGPS()")

            assert page.evaluate("""
                kwNavigation === null &&
                kwPendingNavigation === null &&
                gpsWatch === null &&
                gpsPoints.length === 0
            """)

            passed(device,"Navigation reset")

            assert not errors, errors
            passed(device,"No JavaScript errors")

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

count = sum(
    r["status"]=="PASS" for r in results
)

print("===== FULL TRIP V13 QA =====")
print("EXPECTED: 24")
print("PASS:",count)
print("FAIL:",sum(
    r["status"]=="FAIL" for r in results
))
print("REPORT:",REPORT)

raise SystemExit(
    0 if count==len(results)==24 else 1
)
