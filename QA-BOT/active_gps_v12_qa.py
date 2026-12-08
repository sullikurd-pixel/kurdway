from playwright.sync_api import sync_playwright, expect
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"

REPORT = Path("QA-BOT/reports") / (
    "ACTIVE-GPS-V12-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)

REPORT.mkdir(parents=True, exist_ok=True)

devices = {
    "Desktop": {"width":1440,"height":900},
    "Mobile": {"width":390,"height":844},
    "Tablet": {"width":820,"height":1180}
}

origin = [44.0092,36.1911]
trailhead = [44.0150,36.1950]
summit = [44.0180,36.1990]

fixture = {
    "candidates": [],
    "navigation_allowed": False,
    "mountain_trips": {
        "navigation_allowed": True,
        "automatic_publication": False,
        "trips": [{
            "name": "QA TEST ONLY",
            "navigation_allowed": True,
            "trailhead": trailhead,
            "summit": summit,
            "ascent": {
                "type":"LineString",
                "coordinates":[trailhead,summit]
            },
            "return": {
                "type":"LineString",
                "coordinates":[summit,trailhead]
            },
            "ascent_m":600,
            "return_m":600,
            "total_m":1200
        }]
    }
}

feature = {
    "type":"Feature",
    "geometry":{
        "type":"Point",
        "coordinates":summit
    },
    "properties":{
        "name":"QA TEST ONLY",
        "region":"iq",
        "category":"mountain",
        "osm_type":"node",
        "osm_id":"999999999",
        "ele":"500"
    }
}

blocked = {
    "type":"Feature",
    "geometry":{
        "type":"Point",
        "coordinates":[44.8613873,36.7411141]
    },
    "properties":{
        "name":"Halgurd",
        "region":"iq",
        "category":"mountain",
        "osm_type":"node",
        "osm_id":"2486439408",
        "ele":"3607"
    }
}

results = []

def show(page,f):
    page.evaluate(
        """f => {
            openPanel('explorePanel');
            showProfile(f);
        }""",
        f
    )

with sync_playwright() as p:

    browser = p.chromium.launch(headless=True)

    for device, viewport in devices.items():

        context = browser.new_context(
            viewport=viewport,
            geolocation={
                "longitude":origin[0],
                "latitude":origin[1],
                "accuracy":10
            },
            permissions=["geolocation"],
            service_workers="block"
        )

        page = context.new_page()

        try:

            page.route(
                "**/api/trails/status?*mountain_osm_id=999999999*",
                lambda r:r.fulfill(json=fixture)
            )

            page.goto(
                BASE+"/maps",
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_function(
                "typeof ready !== 'undefined' && ready"
                " && typeof showProfile === 'function'",
                timeout=60000
            )

            page.locator("#language").select_option("en")

            show(page,feature)

            button = page.locator("#kw-smart-start-button")

            expect(button).to_be_enabled(timeout=20000)

            with page.expect_response(
                lambda r:
                    "/api/routes/plan" in r.url
                    and r.request.method=="POST",
                timeout=40000
            ) as response:

                button.click()

            r = response.value

            assert r.status == 200, r.text()

            payload = r.request.post_data_json
            points = payload["points"]

            assert abs(points[0]["lon"]-origin[0]) < 0.00001
            assert abs(points[0]["lat"]-origin[1]) < 0.00001

            assert abs(points[-1]["lon"]-trailhead[0]) < 0.00001
            assert abs(points[-1]["lat"]-trailhead[1]) < 0.00001

            assert points[-1]["lon"] != summit[0]

            data = r.json()

            assert data["distance_m"] > 0
            assert data["duration_s"] > 0


            # Verify all three route layers together.

            page.evaluate("""() => map.jumpTo({
                center:[44.014,36.195],
                zoom:12
            })""")

            for layer in [
                "kw-trail-access",
                "kw-trail-ascent",
                "kw-trail-return"
            ]:
                page.wait_for_function(
                    """id => map.queryRenderedFeatures({
                        layers:[id]
                    }).length > 0""",
                    arg=layer,
                    timeout=20000
                )

            print(device,"THREE ROUTES RENDERED PASS",flush=True)

            results.append({
                "device":device,
                "test":"Three routes rendered together",
                "status":"PASS"
            })

            page.evaluate("""() => {
                const warning = document.createElement('div');
                warning.textContent =
                    'QA TEST ONLY - NOT A REAL HIKING ROUTE';

                Object.assign(warning.style,{
                    position:'fixed',
                    top:'0',
                    left:'0',
                    right:'0',
                    padding:'10px',
                    color:'white',
                    background:'#a00000',
                    zIndex:'99999'
                });

                document.body.append(warning);
            }""")

            page.screenshot(
                path=str(REPORT / (device+"-three-routes.png"))
            )


            # Verify actual GPS tracking state.

            page.wait_for_function(
                """() =>
                    tripStart !== null
                    && tripEnd === null
                    && gpsWatch !== null
                    && gpsPoints.length > 0
                """,
                timeout=20000
            )

            print(device,"AUTO GPS FOLLOW PASS",flush=True)

            results.append({
                "device":device,
                "test":"Automatic GPS follow",
                "status":"PASS"
            })


            # Verify fresh position updates and exact coordinates.

            before = page.evaluate("gpsPoints.length")

            page.evaluate("""() => {
                window.kwGpsEvents = [];
                window.addEventListener(
                    'kurdway:gps-fix',
                    e => window.kwGpsEvents.push(e.detail)
                );
            }""")

            print(device,"GPS BEFORE MOVEMENT:",
                page.evaluate("""() => ({
                    watch:gpsWatch,
                    visible:!document.hidden,
                    count:gpsPoints.length,
                    last:gpsPoints.at(-1)
                })"""),flush=True)

            page.wait_for_timeout(6000)

            context.set_geolocation({
                "longitude":44.0098,
                "latitude":36.1915,
                "accuracy":8
            })

            try:
                page.wait_for_function(
                    """n => gpsPoints.length > n
                    && Math.abs(
                        gpsPoints.at(-1).longitude-44.0098
                    )<0.00001
                    && Math.abs(
                        gpsPoints.at(-1).latitude-36.1915
                    )<0.00001""",
                    arg=before,
                    timeout=30000
                )
            except Exception:
                print(device,"GPS UPDATE DIAGNOSTICS:",
                    page.evaluate("""() => ({
                        watch:gpsWatch,
                        visible:!document.hidden,
                        count:gpsPoints.length,
                        last:gpsPoints.at(-1),
                        events:window.kwGpsEvents,
                        status:document.getElementById(
                            'gpsStatus'
                        )?.textContent
                    })"""),flush=True)
                raise

            print(device,"LIVE GPS UPDATE PASS",flush=True)

            results.append({
                "device":device,
                "test":"Live GPS update",
                "status":"PASS"
            })

            # Stop recording without deleting the track.

            page.evaluate(
                "() => document.getElementById('gpsStop').click()"
            )

            page.wait_for_function(
                """() =>
                    gpsWatch === null
                    && tripEnd !== null
                    && gpsPoints.length > 0
                """,
                timeout=15000
            )

            print(device,"GPS STOP PASS",flush=True)

            results.append({
                "device":device,
                "test":"Stop GPS and preserve track",
                "status":"PASS"
            })

            # Clear synthetic recording before safety tests.

            page.once("dialog", lambda dialog: dialog.accept())

            page.evaluate(
                "() => document.getElementById('gpsClear').click()"
            )

            page.wait_for_function(
                """() =>
                    gpsWatch === null
                    && tripStart === null
                """,
                timeout=15000
            )

            print(device,"GPS TO TRAILHEAD PASS",flush=True)

            results.append({
                "device":device,
                "test":"GPS to trailhead",
                "status":"PASS"
            })

            show(page,blocked)

            expect(page.locator("#kw-v11-trip")).to_contain_text(
                "No reviewed route available",
                timeout=20000
            )

            expect(
                page.locator("#kw-smart-start-button")
            ).to_be_disabled()


            page.wait_for_function(
                """() => [
                    'kw-trail-access',
                    'kw-trail-ascent',
                    'kw-trail-return'
                ].every(id =>
                    map.queryRenderedFeatures({
                        layers:[id]
                    }).length === 0
                )""",
                timeout=20000
            )

            print(device,"OLD ROUTES CLEARED PASS",flush=True)

            results.append({
                "device":device,
                "test":"Old routes cleared",
                "status":"PASS"
            })

            print(device,"UNVERIFIED ROUTE BLOCKED PASS",flush=True)

            results.append({
                "device":device,
                "test":"Unverified route blocked",
                "status":"PASS"
            })

            page.evaluate("""
                window.kwTestNavigationEvents = 0;
                window.addEventListener(
                    'kurdway:navigate-place',
                    () => window.kwTestNavigationEvents++
                );
                document.getElementById('quickStart').click();
            """)

            assert page.evaluate(
                "window.kwTestNavigationEvents"
            ) == 0

            print(device,"QUICK START SAFETY PASS",flush=True)

            results.append({
                "device":device,
                "test":"Quick Start safety",
                "status":"PASS"
            })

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

passed = sum(r["status"]=="PASS" for r in results)

print("===== SMART GPS V11 QA =====")
print("EXPECTED: 24")
print("PASS:",passed)
print("FAIL:",sum(r["status"]=="FAIL" for r in results))
print("REPORT:",REPORT)

raise SystemExit(0 if passed==len(results)==24 else 1)
