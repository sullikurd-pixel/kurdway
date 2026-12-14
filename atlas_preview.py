"""Authenticated local MapLibre preview. Run with --check for browser regression."""
import argparse
import asyncio
import hashlib
import hmac
import secrets
import socket
import time
from pathlib import Path

import httpx
import uvicorn
from starlette.responses import Response, HTMLResponse

from atlas_map_integration_audit import ROOT, SPATIAL, NAMES, EXPECTED
from atlas_private_http import create_private_app
from server import app as website

ROUTE = "/api/routes/plan"
MAP_RESOURCES = {
    "/brand-logo", "/maps.css", "/maps.webmanifest", "/smart-navigation.js",
    "/live-navigation.js", "/navigation-eta.js", "/elevation-navigation.js",
    "/maps-ui.js", "/places-ui.js", "/offline-routes.js", "/route-ui.js",
    "/map-expansion.js", "/api/geography/peaks", "/api/geography/places",
    "/api/geography/places/viewport", "/api/geography/search",
    "/api/geography/expansion", "/api/trails/status", "/api/weather", ROUTE,
}
VIEW = "/api/private/atlas/viewport"
LIBS = {
    "contour.js": "e558b23125a14d85fcffb7b5c556babbd7b99cdb6335a2ac5fa0221c4ae5436e",
    "gl.js": "1525f971223d81f169f049f1ce50083e6f1643aa6b0ea0716653a550d2d57fc2",
    "gl.css": "43c1d886b5fdf0aac4e7135bd6f84b823d9f48283a648012665f9be52c01389f",
    "rtl.js": "d1c69035295613baaf83fe23fd9266b0eaed7e5e472e9632b0b5438afc3f589e",
}


def preview(directory, host, session):
    token = secrets.token_urlsafe(32)
    gateway = create_private_app(SPATIAL, EXPECTED[SPATIAL], NAMES, EXPECTED[NAMES], token)
    assets = {}
    for name, digest in LIBS.items():
        data = (directory / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected library hash for {name}")
        assets["/" + name] = data
    for name in ("atlas-map-loader.mjs", "atlas-map-view.mjs"):
        assets["/" + name] = (ROOT / name).read_bytes()
    html = (ROOT / "maps.html").read_text().replace(
        "https://unpkg.com/maplibre-gl@5.6.2/dist/maplibre-gl.", "/gl."
    ).replace('https://unpkg.com/maplibre-contour@0.1.0/dist/index.min.js', '/contour.js').replace('</body>', '<script type="module" src="/atlas-map-view.mjs"></script></body>')
    assets["/maps.js"] = (ROOT / "maps.js").read_bytes().replace(
        b"https://unpkg.com/@mapbox/mapbox-gl-rtl-text@0.3.0/dist/mapbox-gl-rtl-text.js",
        b"/rtl.js"
    )
    deadline = time.monotonic() + 1800
    slots = asyncio.Semaphore(3)

    async def app(scope, receive, send):
        headers = scope["headers"]
        path = scope["path"]
        supplied = [v for k, v in headers if k == b"x-preview-session"]
        if (scope["client"][0] != "127.0.0.1"
                or scope["method"] != ("POST" if path == ROUTE else "GET")
                or time.monotonic() >= deadline
                or [v for k, v in headers if k == b"host"] != [host.encode()]
                or any(k.startswith((b"x-forwarded", b"forwarded", b"x-real-ip",
                                     b"x-kurdway-private")) for k, v in headers)
                or len(supplied) != 1 or not hmac.compare_digest(supplied[0], session)):
            return await Response(status_code=403)(scope, receive, send)
        scope = dict(scope, headers=[(k, v) for k, v in headers if k != b"x-preview-session"])
        if path == VIEW:
            if slots.locked():
                return await Response(status_code=429)(scope, receive, send)
            scope["headers"].append((b"x-kurdway-private-token", token.encode()))
            async with slots:
                return await gateway(scope, receive, send)
        if path == "/maps":
            response = HTMLResponse(html, headers={
                "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
            })
        elif path in assets:
            mime = "text/css" if path.endswith(".css") else "text/javascript"
            response = Response(assets[path], media_type=mime)
        elif path in MAP_RESOURCES:
            return await website(scope, receive, send)
        else:
            response = Response(status_code=404)
        await response(scope, receive, send)

    return app


# Browser quality gate
async def exercise(page):
    page.set_default_timeout(30000)
    panel = page.locator("#atlas-panel")
    ready = page.locator('#atlas-panel[data-state="ready"]')
    async def wait(expression, arg=None):
        async with asyncio.timeout(30):
            while not await page.evaluate(expression, arg):
                await asyncio.sleep(.1)

    await panel.wait_for()
    await page.evaluate("map.jumpTo({center:[44.01,36.19],zoom:7})")
    await page.locator('#atlas-panel[data-state="zoom_in_required"]').wait_for()
    await page.evaluate("map.jumpTo({center:[29,41],zoom:9})")
    await page.locator('#atlas-panel[data-state="detail_limit_reached"]').wait_for()
    if "Incomplete" not in await panel.inner_text():
        raise RuntimeError("Missing incomplete status")
    await page.evaluate("map.jumpTo({center:[44.01,36.19],zoom:11})")
    print("Zoom suppression and real dense viewport limit passed")
    for width, height, language, direction in (
        (1280, 800, "en", "ltr"), (820, 1024, "ckb", "rtl"), (390, 844, "ku", "ltr")
    ):
        await page.set_viewport_size({"width": width, "height": height})
        await page.locator("#language").select_option(language)
        await ready.wait_for()
        if not (await panel.get_attribute("dir") == direction):
            raise RuntimeError("Wrong map direction")
        if not (await page.evaluate("map.getSource('kw-atlas').getData().then(d=>d.features.length>0)")):
            raise RuntimeError("Empty map source")
        await panel.locator("summary").click()
        label = await page.evaluate("""async () =>
            (await map.getSource('kw-atlas').getData()).features[0].properties.category_label""")
        await panel.locator("input").fill("zzzz_unmatched")
        if not ("0 /" in await panel.inner_text()):
            raise RuntimeError("Filter did not clear map")

        await panel.locator("input").fill(label)
        await panel.locator("div button").first.press("Enter")
        card = page.locator(".maplibregl-popup article")
        await card.wait_for()
        if await card.get_attribute("dir") != direction:
            raise RuntimeError("Card direction mismatch")
        await page.keyboard.press("Escape")
        await panel.locator("summary").click()
        await panel.locator("input").fill("")
        await panel.locator("select").select_option(index=1)
        await wait("""async () => {
            const data = await map.getSource('kw-atlas').getData();
            const key = document.querySelector('#atlas-panel select').value;
            return data.features.length && data.features.every(f => f.properties.category === key);
        }""")
        await panel.locator("select").select_option(index=0)
        await panel.locator("summary").click()
        print(width, language, await panel.locator("summary").inner_text())

    async def click_layer(layer):
        position = """layer => {
            const canvas = map.getCanvas(), rect = canvas.getBoundingClientRect();
            const center = map.project(map.getCenter());
            const targets = map.queryRenderedFeatures({layers:[layer]})
                .map(f => map.project(f.geometry.coordinates))
                .sort((a,b) => a.dist(center)-b.dist(center));
            for (const point of targets) {
                const x = point.x + rect.left, y = point.y + rect.top;
                if (document.elementFromPoint(x,y) === canvas) return [x,y];
            }
            return null;
        }"""
        await wait(position, layer)
        await page.mouse.click(*await page.evaluate(position, layer))

    await wait("() => map.queryRenderedFeatures({layers:['kw-atlascounts']}).length > 0")
    await click_layer("kw-atlasgroups")
    await wait("() => map.getZoom()>11 && !map.isMoving()")
    await ready.wait_for()
    await page.evaluate("""async () => {
        const d=await map.getSource('kw-atlas').getData();
        map.jumpTo({center:d.features[0].geometry.coordinates,zoom:16})
    }""")
    await ready.wait_for()
    await wait("() => map.queryRenderedFeatures({layers:['kw-atlaslabels']}).length > 0")
    await click_layer("kw-atlaspoints")
    await page.locator(".maplibregl-popup article").get_by_text("ODbL", exact=False).wait_for()
    await page.locator(".maplibregl-popup article button").click()
    await wait("() => document.querySelector('#routeTo').value && !document.querySelector('#routeFrom').value")
    await page.context.set_geolocation({"latitude": 36.19, "longitude": 44.01, "accuracy": 10})
    await page.context.grant_permissions(["geolocation"], origin=page.url.split("/maps")[0])
    requests = []

    async def unavailable(route):
        requests.append(route.request.post_data_json["points"])
        await route.fulfill(status=503, json={"detail": "Routing unavailable"})

    await page.route("**/api/routes/plan", unavailable)
    await page.locator("#gpsFrom").click()
    await wait("() => document.querySelector('#routeStatus').textContent === 'Routing unavailable'")
    if requests[0][0] != {"lat": 36.19, "lon": 44.01} or await page.locator("#followRoute").is_visible():
        raise RuntimeError("Unexpected GPS origin or route available after error")
    await page.locator("#calculateReturn").click()
    await wait("() => document.querySelector('#routeStatus').textContent === 'Routing unavailable'")
    if len(requests) != 2 or requests[1] != requests[0][::-1]:
        raise RuntimeError("Return request must reverse endpoints")
    await page.unroute("**/api/routes/plan", unavailable)
    print("GPS origin, destination, reverse routing and unavailable engine passed")
    await page.locator("#openGPS").click()
    if not (await page.locator("#gpsPanel").is_visible()):
        raise RuntimeError("GPS panel hidden")
    await page.locator("#gpsStart").click()
    await wait("() => gpsPoints.length > 0 && gpsWatch !== null")
    await page.locator("#gpsPause").click()
    await wait("() => gpsWatch === null")
    await page.locator("#gpsResume").click()
    await wait("() => gpsWatch !== null")
    await page.locator("#gpsStop").click()
    await wait("() => gpsWatch === null && tripEnd !== null && !map.isMoving()")
    await page.locator("#openGPS").click()
    await page.locator("#openPlan").click()
    if not (await page.locator("#planPanel").is_visible()):
        raise RuntimeError("Route panel hidden")
    await page.locator("#openPlan").click()
    await ready.wait_for()
    await page.route("**/viewport?*", lambda r: r.fulfill(status=503), times=1)
    await page.evaluate("map.panBy([1,1],{duration:0})")
    await page.locator('#atlas-panel[data-state="error"]').wait_for()
    await panel.locator("summary").click()
    await panel.locator("button").click()
    await ready.wait_for()
    print("Cluster expansion, card, GPS and planning controls, retry passed")
    # Isolated browser context, synthetic positions and directed fixture lines only.
    await page.evaluate("clearGPS()")
    await page.context.set_geolocation({"latitude": 60, "longitude": 9.99, "accuracy": 5})
    trailhead, summit = [10, 60], [10.01, 60.01]
    lines = {"access": [[9.99, 60], trailhead], "ascent": [trailhead, summit],
             "return": [summit, [10.008, 60.003], trailhead]}
    stages = []

    async def stage_response(route):
        payload = route.request.post_data_json
        stage = payload["stage"]
        stages.append(stage)
        if payload["revision"] != "a"*64 or payload["trip_id"] != "fixture":
            return await route.abort()
        await route.fulfill(json={
            "stage": stage, "geometry": {"type": "LineString", "coordinates": lines[stage]},
            "revision": payload["revision"], "navigation_allowed": True, "duration_s": 900,
            "distance_m": 1200, "coverage": "reviewed_line", "elevation_profile": None,
            "validation": "reviewed_endpoints" if stage == "ascent" else "reviewed_match"
        })

    await page.route("**/api/routes/plan", stage_response)
    await page.evaluate("""() => {
        const stages={};
        for(const stage of ['ascent','return'])
            stages[stage]={stage,navigation_allowed:true,coverage:'reviewed_line'};
        kwBeginExpedition({navigation_allowed:true,id:'fixture',revision:'a'.repeat(64),stages,
            trailhead:[10,60],summit:[10.01,60.01]},'iq',123);
    }""")
    await wait("() => kwNavigation?.phase==='access' && gpsWatch!==null")
    for destination, next_stage in ((trailhead, "ascent"), (summit, "return")):
        for _ in range(3):
            await asyncio.sleep(1.05)
            await page.evaluate("""([longitude,latitude])=>window.dispatchEvent(new CustomEvent(
                'kurdway:gps-fix',{detail:{longitude,latitude,time:Date.now(),accuracy:5}}))""", destination)
        await page.locator("#kw-confirm-stage").click()
        await wait("stage => kwNavigation?.active?.stage===stage", next_stage)
    if stages != ["access", "ascent", "return"]:
        raise RuntimeError("Stage isolation failed")
    await page.evaluate("stopGPS()")
    print("Synthetic access, confirmed hiking and independent return passed")


async def relay(transport, origin, session, method, url, headers, body):
    """Keep the secret out of Playwright request objects and its diagnostics."""
    target = httpx.URL(url)
    if (not url.startswith(origin + "/") or target.scheme != "http"
            or target.host != "127.0.0.1" or target.userinfo
            or target.port != httpx.URL(origin).port):
        return 403, {}, b""
    if method not in {"GET", "POST"} or len(body) > 65536:
        return 403, {}, b""
    if method == "POST" and (url != origin + ROUTE or headers.get("origin") != origin):
        return 403, {}, b""
    # Direct transport has no cookie jar, request logging or redirect handling.
    outgoing = {k: headers[k] for k in ("content-type", "origin") if k in headers}
    outgoing["x-preview-session"] = session
    request = httpx.Request(method, target, headers=outgoing, content=body)
    try:
        async with asyncio.timeout(30):
            response = await transport.handle_async_request(request)
            try:
                if response.is_redirect:
                    return 502, {}, b""
                payload = bytearray()
                async for block in response.aiter_bytes():
                    if len(payload) + len(block) > 16 * 1024 * 1024:
                        return 502, {}, b""
                    payload.extend(block)
                allowed = {"content-type", "cache-control", "content-security-policy",
                           "referrer-policy", "x-content-type-options", "x-robots-tag",
                           "pragma", "permissions-policy"}
                response_headers = {k: v for k, v in response.headers.items() if k in allowed}
                return response.status_code, response_headers, bytes(payload)
            finally:
                await response.aclose()
    except (httpx.HTTPError, TimeoutError, OSError):
        return 503, {"cache-control": "no-store"}, b""


async def run(directory, check):
    from playwright.async_api import async_playwright
    session = secrets.token_urlsafe(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = f"127.0.0.1:{sock.getsockname()[1]}"
        origin = "http://" + host
        config = uvicorn.Config(preview(directory, host, session.encode()), lifespan="off",
                                proxy_headers=False, access_log=False, ws="none", log_level="warning")
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                if task.done():
                    raise RuntimeError("Preview failed to start")
                await asyncio.sleep(.05)
            async with (async_playwright() as pw,
                        httpx.AsyncHTTPTransport(trust_env=False, retries=0) as transport):
                browser = await pw.chromium.launch(headless=check)
                page = await browser.new_page(service_workers="block")
                if not ((await page.request.get(origin + VIEW)).status == 403):
                    raise RuntimeError("Unauthorized access was not rejected")

                async def local(route):
                    req = route.request
                    if req.url.startswith(origin + "/"):
                        if (req.frame != page.main_frame
                                or (req.is_navigation_request() and req.url != origin + "/maps")
                                or (not req.is_navigation_request() and page.url != origin + "/maps")
                                or (req.method != "GET" and not (
                                    req.url == origin + ROUTE and req.method == "POST"
                                    and len(req.post_data_buffer or b"") <= 65536))):
                            return await route.abort()
                        status, headers, body = await relay(
                            transport, origin, session, req.method, req.url,
                            req.headers, req.post_data_buffer or b"")
                        if not page.is_closed():
                            await route.fulfill(status=status, headers=headers, body=body)
                        return
                    if req.is_navigation_request():
                        return await route.abort()
                    if check:
                        if req.url == "https://tiles.openfreemap.org/styles/liberty":
                            return await route.fulfill(json={
                                "version": 8, "sources": {}, "layers": [],
                                "glyphs": "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf"
                            })
                        if req.url.startswith("https://tiles.openfreemap.org/fonts/"):
                            name = req.url.rsplit("/", 1)[-1]
                            if name in {f"{i}-{i+255}.pbf" for i in range(0, 65536, 256)}:
                                path = directory / name
                                if not path.is_file():
                                    print("Missing glyph range", name)
                                if path.is_file():
                                    return await route.fulfill(path=path, headers={"Access-Control-Allow-Origin": "*"})
                        return await route.abort()
                    await route.continue_()

                await page.route("**/*", local)
                if check:
                    errors = []
                    page.on("pageerror", lambda e: errors.append(e.name))
                    page.on("console", lambda m: print("Map resource error") if m.text.startswith("KURDWAY map:") else None)
                await page.goto(origin + "/maps", wait_until="domcontentloaded")
                if check:
                    async with asyncio.timeout(180):
                        await exercise(page)
                    if errors:
                        raise RuntimeError(f"Browser exceptions: {errors}")
                else:
                    await page.wait_for_event("close", timeout=1800000)
                await page.unroute_all(behavior="wait")
                await browser.close()
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run checks without Python optimization")
    parser = argparse.ArgumentParser()
    parser.add_argument("libraries", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.libraries, args.check))
