from playwright.sync_api import sync_playwright
from pathlib import Path
from datetime import datetime
import ast
import json

BASE = "http://127.0.0.1:8782"

REPORT = Path("QA-BOT/reports") / (
    "ETA-NAVIGATION-V14-" +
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


def live_status(page,expected):

    page.wait_for_function(
        """status =>
            document.getElementById(
                'kw-live-navigation'
            )?.dataset.status === status
        """,
        arg=expected,
        timeout=15000
    )

def live_progress(page):

    return page.locator(
        "#kw-live-navigation progress"
    ).evaluate("(el) => el.value")

def no_distance(page):

    assert page.locator(
        "#kw-live-navigation progress"
    ).count()==0

    text=page.locator(
        "#kw-live-navigation"
    ).inner_text()

    assert " km" not in text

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

            live_status(page,"on_route")

            assert live_progress(page)<=5

            passed(device,"Live ascent distance")

            assert page.locator(
                "#kw-navigation-eta"
            ).count()==0

            passed(device,"No premature ETA")

            # Measure actual elapsed time in the
            # simulated browser GPS session.

            for step in range(1,14):

                fraction=step/100

                point=[
                    TRAILHEAD[0]+(
                        SUMMIT[0]-TRAILHEAD[0]
                    )*fraction,
                    TRAILHEAD[1]+(
                        SUMMIT[1]-TRAILHEAD[1]
                    )*fraction
                ]

                page.wait_for_timeout(4200)

                fix(page,point)

            eta=page.locator(
                "#kw-navigation-eta"
            )

            eta.wait_for(
                state="visible",
                timeout=10000
            )

            seconds=int(eta.get_attribute(
                "data-remaining-seconds"
            ))

            assert 0<seconds<=172800

            passed(device,"Measured ETA visible")


            # Move gradually along the ascent.
            for step in range(1,6):

                fraction=step/10

                point=[
                    TRAILHEAD[0]+(
                        SUMMIT[0]-TRAILHEAD[0]
                    )*fraction,
                    TRAILHEAD[1]+(
                        SUMMIT[1]-TRAILHEAD[1]
                    )*fraction
                ]

                fix(page,point)

            midpoint=point

            live_status(page,"on_route")

            assert 45<=live_progress(page)<=55

            passed(device,"Live halfway progress")

            # Inject an inaccurate fix into the
            # navigation event in this test browser.
            page.evaluate("""
                p => window.dispatchEvent(
                    new CustomEvent(
                        'kurdway:gps-fix',
                        {
                            detail:{
                                longitude:p[0],
                                latitude:p[1],
                                accuracy:150,
                                time:Date.now()
                            }
                        }
                    )
                )
            """,midpoint)

            live_status(page,"gps_unreliable")
            no_distance(page)

            passed(device,"Poor GPS hides distance")

            assert page.locator(
                "#kw-navigation-eta"
            ).count()==0

            passed(device,"Poor GPS hides ETA")


            # Simulate leaving the route.
            offroute=[
                midpoint[0]+0.003,
                midpoint[1]
            ]

            fix(page,offroute)

            live_status(page,"possible_deviation")
            no_distance(page)

            fix(page,offroute)
            fix(page,offroute)

            live_status(page,"off_route")
            no_distance(page)

            passed(device,"Confirmed deviation warning")

            fix(page,midpoint)

            live_status(page,"on_route")

            assert 45<=live_progress(page)<=55

            passed(device,"Return to route restores distance")

            # No new GPS fixes: old metrics must expire.
            live_status(page,"waiting")
            no_distance(page)

            passed(device,"Stale GPS hides old metrics")

            fix(page,midpoint)

            live_status(page,"on_route")


            arrive(page,SUMMIT)
            phase(page,"return")
            passed(device,"Automatic return phase")

            live_status(page,"on_route")

            assert live_progress(page)<=5

            passed(device,"Return phase distance reset")


            arrive(page,TRAILHEAD)
            phase(page,"complete")
            passed(device,"Arrival recorded")

            live_status(page,"complete")

            no_distance(page)

            passed(device,"Live arrival status")

            assert page.locator(
                "#kw-navigation-eta"
            ).count()==0

            passed(device,"Arrival clears ETA")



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

            assert page.locator(
                "#kw-live-navigation"
            ).count()==0

            passed(device,"Live panel cleared")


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

print("===== LIVE NAVIGATION V14 QA =====")
print("EXPECTED: 63")
print("PASS:",count)
print("FAIL:",sum(
    r["status"]=="FAIL" for r in results
))
print("REPORT:",REPORT)

raise SystemExit(
    0 if count==len(results)==63 else 1
)
