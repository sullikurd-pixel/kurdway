import base64
import os
import re
from playwright.sync_api import sync_playwright, expect

base = "http://127.0.0.1:8782"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("KURDWAY_CHROMIUM"))
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(base + "/outdoor.html#explore")
    query = page.locator("#query")
    expect(query).to_be_visible()
    with page.expect_response(lambda r: "/api/geography/search?" in r.url) as result:
        query.fill("Halgurd")
    response = result.value
    assert response.ok, response.status
    features = response.json()["features"]
    print("Real search HTTP", response.status, "matches", len(features), flush=True)
    require_approach = os.environ.get("KURDWAY_EXPECT_HALGURD_APPROACH") == "1"
    if features:
        page.locator("#results button").first.click(timeout=9000)
        expect(page.locator("#profile h1")).to_contain_text(re.compile("Hall?gurd", re.I))
        approach = page.get_by_role("link", name="Start · Choman approach information")
        if require_approach or approach.is_visible():
            expect(approach).to_have_attribute(
                "href", "https://www.zagrosmountaintrail.org/stage13-choman-to-halgurd-base"
            )
            coverage = page.get_by_role("region", name="Route coverage")
            expect(coverage.get_by_text("Choman · approach reference")).to_be_visible()
            expect(coverage.get_by_text("No verified option")).to_have_count(2)
            page.locator("#kwTracksNav").click(timeout=5000)
            expect(page.locator("#tracks-screen")).to_be_visible()
            expect(page.locator("#trackStart")).to_be_hidden()
            print("PASS Halgurd approach and unverified summit routes", flush=True)
        page.goto(base + "/outdoor.html#explore")
    elif require_approach:
        raise AssertionError("The required Halgurd destination is missing from the catalogue.")

    page.route("**/api/geography/search?*", lambda route: route.fulfill(json={
        "type": "FeatureCollection", "features": [{
            "type": "Feature", "geometry": {"type": "Point", "coordinates": [44.85, 36.73]},
            "properties": {
                "name": "QA summit", "category": "mountain", "region": "iq",
                "position_type": "mapped_point"
            }
        }]
    }))
    query.fill("QA summit")
    page.locator("#results button").first.click(timeout=9000)
    expect(page.locator("#profile h1")).to_have_text("QA summit")
    print("PASS test destination profile", flush=True)
    page.get_by_role("link", name="Start · choose trailhead").click()
    expect(page).to_have_url(re.compile(r"/maps\?.*intent=plan.*activity=hiking"))
    print("PASS Start opens hiking planner", flush=True)
    for language, direction in (("ckb", "rtl"), ("ku", "ltr"), ("en", "ltr")):
        page.locator("#language").select_option(language)
        expect(page.locator("html")).to_have_attribute("lang", language)
        expect(page.locator("html")).to_have_attribute("dir", direction)
        print("PASS language", language, direction, flush=True)
    for path, asset in (("/offline-routes", "/offline-routes.js"), ("/media-studio", "/media-studio.js")):
        with page.expect_response(lambda r: r.url == base + asset) as loaded:
            page.goto(base + path)
        assert loaded.value.ok
        print("PASS browser loaded", path, flush=True)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aMZkAAAAASUVORK5CYII=")
    page.locator("#files").set_input_files({"name":"qa.png","mimeType":"image/png","buffer":png})
    expect(page.locator("#clips")).to_contain_text("qa.png")
    page.locator("#clear").click()
    expect(page.locator("#clips .clip")).to_have_count(0)
    print("PASS add and clear local media", flush=True)
    page.goto(base + "/offline-routes")
    page.locator("#prepare").click()
    expect(page.locator("#cache")).to_contain_text("Offline page files saved", timeout=22000)
    page.context.set_offline(True)
    page.reload()
    expect(page.locator("#prepare")).to_be_visible()
    print("PASS offline route page reloads without network", flush=True)
    browser.close()
