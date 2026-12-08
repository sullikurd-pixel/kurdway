from playwright.sync_api import sync_playwright, expect
from pathlib import Path
from datetime import datetime
import json

BASE = "http://127.0.0.1:8782"

REPORT = Path("QA-BOT/reports") / (
    "MOUNTAIN-V11-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)

REPORT.mkdir(parents=True, exist_ok=True)

devices = {
    "Desktop": {"width":1440,"height":900},
    "Mobile": {"width":390,"height":844},
    "Tablet": {"width":820,"height":1180}
}

halgurd = {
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

# Synthetic geometry for isolated browser testing only.

ascent = [[10.0,60.0],[10.005,60.005],[10.01,60.01]]
descent = [[10.01,60.01],[10.008,60.002],[10.0,60.0]]

fixture = {
    "region":"iq",
    "mountain_osm_id":999999999,
    "candidates":[],
    "navigation_allowed":False,
    "mountain_trips":{
        "navigation_allowed":True,
        "automatic_publication":False,
        "trips":[{
            "name":"QA TEST ONLY",
            "navigation_allowed":True,
            "trailhead":ascent[0],
            "summit":ascent[-1],
            "ascent":{
                "type":"LineString",
                "coordinates":ascent
            },
            "return":{
                "type":"LineString",
                "coordinates":descent
            },
            "ascent_m":1250,
            "return_m":1350,
            "total_m":2600
        }]
    }
}

synthetic = {
    "type":"Feature",
    "geometry":{
        "type":"Point",
        "coordinates":[10.01,60.01]
    },
    "properties":{
        "name":"QA TEST ONLY",
        "region":"iq",
        "category":"mountain",
        "osm_type":"node",
        "osm_id":"999999999",
        "ele":"100"
    }
}

results = []

def show(page, feature):
    page.evaluate(
        """f => {
            openPanel('explorePanel');
            showProfile(f);
        }""",
        feature
    )

def test_empty(page):

    show(page, halgurd)

    expect(page.locator("#kw-v11-trip")).to_contain_text(
        "No reviewed route available",
        timeout=20000
    )

    expect(
        page.locator("#kw-smart-start-button")
    ).to_be_disabled()

def test_geometry(page):

    page.route(
        "**/api/trails/status?*mountain_osm_id=999999999*",
        lambda route: route.fulfill(json=fixture)
    )

    show(page, synthetic)

    expect(page.locator("#kw-v11-trip")).to_contain_text(
        "2.60 km",
        timeout=20000
    )

    page.evaluate(
        """() => map.jumpTo({
            center:[10.005,60.005],
            zoom:13
        })"""
    )

    for layer in [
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

    page.evaluate("""() => {
        const warning = document.createElement('div');
        warning.textContent = 'QA TEST ONLY — NOT A REAL ROUTE';
        Object.assign(warning.style,{
            position:'fixed',
            top:'0',
            left:'0',
            zIndex:'99999',
            background:'#a00000',
            color:'white',
            padding:'10px'
        });
        document.body.append(warning);
    }""")

def test_switch(page):

    show(page, halgurd)

    expect(page.locator("#kw-v11-trip")).to_contain_text(
        "No reviewed route available",
        timeout=20000
    )

    page.wait_for_function(
        """() => [
            'kw-trail-ascent',
            'kw-trail-return',
            'kw-trail-access'
        ].every(id =>
            map.queryRenderedFeatures({
                layers:[id]
            }).length === 0
        )""",
        timeout=20000
    )

with sync_playwright() as p:

    browser = p.chromium.launch(headless=True)

    for device, viewport in devices.items():

        context = browser.new_context(
            viewport=viewport,
            service_workers="block"
        )

        page = context.new_page()

        try:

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

            for name, test in [
                ("Unverified route blocked",test_empty),
                ("Automatic ascent and return",test_geometry),
                ("Destination switch",test_switch)
            ]:

                try:

                    test(page)

                    results.append({
                        "device":device,
                        "test":name,
                        "status":"PASS"
                    })

                    print(device,name,"PASS",flush=True)

                except Exception as error:

                    results.append({
                        "device":device,
                        "test":name,
                        "status":"FAIL",
                        "error":str(error)
                    })

                    print(
                        device,name,"FAIL",str(error),
                        flush=True
                    )

        except Exception as error:

            results.append({
                "device":device,
                "test":"Browser initialization",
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

print("===== SMART MOUNTAIN V11 QA =====")
print("TOTAL:",len(results))
print("PASS:",passed)
print("FAIL:",len(results)-passed)
print("REPORT:",REPORT)

raise SystemExit(0 if passed==len(results)==9 else 1)
