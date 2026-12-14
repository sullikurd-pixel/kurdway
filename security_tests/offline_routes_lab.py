"""Loopback-only Chromium regression with synthetic private route and GPS data."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "/offline-routes": ("offline-routes.html", "text/html"),
    "/offline-routes.js": ("offline-routes.js", "text/javascript"),
    "/offline-routes.css": ("offline-routes.css", "text/css"),
    "/offline-routes-sw.js": ("offline-routes-sw.js", "text/javascript"),
}


class Shell(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def do_GET(self):
        if self.path not in ASSETS or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(404)
            return
        name, mime = ASSETS[self.path]
        data = (ROOT / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if mime == "text/html":
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; connect-src 'none'; worker-src 'self'; "
                             "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def exercise(page, url):
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(exc.name))
    page.add_init_script("""
        window.callbacks=[];
        window.clears=[];
        Object.defineProperty(navigator,'geolocation',{value:{
            watchPosition(ok,fail){callbacks.push({ok,fail});return callbacks.length-1},
            clearWatch(id){clears.push(id)}
        }});
        window.fix=(id,age=0,accuracy=5)=>callbacks[id].ok({
            coords:{longitude:10,latitude:60,accuracy},timestamp:Date.now()-age
        });
    """)
    page.goto(url)
    page.locator("#prepare").click()
    expect(page.locator("#cache")).to_contain_text("Page saved")
    page.evaluate("""() => window.KurdwayOfflineRoutes.save({
        distance_m:1112,geometry:{type:'LineString',coordinates:[[10,60],[10,60.01]]}
    },'<b>fixture</b>')""")
    page.context.set_offline(True)
    response = page.reload()
    require(response.from_service_worker, "Expected offline service worker response")
    require(page.locator("#routes option").count() == 1, "Missing saved fixture")
    require(page.locator("#details b").count() == 0, "Route name interpreted as markup")
    for lang, direction, width in (("en", "ltr", 1280), ("ckb", "rtl", 820), ("kmr", "ltr", 360)):
        page.set_viewport_size({"width": width, "height": 800})
        page.select_option("#locale", lang)
        require(page.evaluate("document.documentElement.dir") == direction, "Wrong layout direction")
        require(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Horizontal overflow")
        page.click("#reverse")
    page.reload()
    require(page.evaluate("document.documentElement.lang") == "kmr", "Legacy preference lost")
    page.select_option("#locale", "en")
    page.click("#gps")
    page.evaluate("fix(0)")
    status = page.locator("#position")
    require("Distance to line" in status.inner_text(), "Missing route offset")
    page.click("#stop")
    page.evaluate("fix(0)")
    require(status.inner_text() == "GPS off", "Delayed location revived a stopped watch")
    page.click("#gps")
    page.evaluate("callbacks[0].fail();fix(1,31000)")
    require("outdated" in status.inner_text(), "Expired GPS fix used")
    page.evaluate("fix(1,1000,200)")
    require("Low GPS accuracy" in status.inner_text(), "Poor fix accepted")
    page.evaluate("fix(1)")
    require("Distance to line" in status.inner_text(), "Fresh position did not recover")
    page.evaluate("window.dispatchEvent(new Event('pagehide'));fix(1)")
    require(page.evaluate("clears.join(',')") == "0,1", "Watches were not cleared")
    require(status.inner_text() == "GPS off", "Position persisted after page hide")
    saved = page.evaluate("JSON.parse(localStorage.getItem('kurdway-offline-routes-v1'))")
    require(set(saved[0]) == {"id", "name", "lines", "savedAt", "distance_m"}, "Unexpected persisted fields")
    backup = {"format": "kurdway-private-route-v1", "route": {**saved[0], "extra": "discard"}}

    def restore():
        page.set_input_files("#import", {"name": "route.json", "mimeType": "application/json",
                                         "buffer": json.dumps(backup).encode()})

    restore()
    expect(page.locator("#routes option")).to_have_count(2)
    require(page.evaluate("!localStorage.getItem('kurdway-offline-routes-v1').includes('discard')"),
            "Unexpected backup field persisted")
    backup["route"]["lines"] = [[[200, 0], [10, 0]]]
    restore()
    expect(page.locator("#notice")).to_contain_text("Check")
    require(page.locator("#routes option").count() == 2, "Invalid backup changed route store")
    page.click("#packTitle")
    page.select_option("#region", "BAŞÛR")
    page.select_option("#packRoutes", value=[r["id"] for r in page.evaluate(
        "JSON.parse(localStorage.getItem('kurdway-offline-routes-v1'))")])
    with page.expect_download() as downloaded:
        page.click("#pack")
    package = json.loads(downloaded.value.path().read_bytes())
    require(len(package["payload"]["routes"]) == 2, "Wrong package size")
    require(package["payload"]["navigation_allowed"] is False, "Imported guidance must stay disabled")
    # Emulate an empty second browser store using only synthetic lab records.
    store = "kurdway-offline-routes-v1"
    page.evaluate("k=>localStorage.setItem(k,'[]')", store)
    page.reload()

    def upload(data):
        page.set_input_files("#import", {"name": "region.json", "mimeType": "application/json",
                                         "buffer": json.dumps(data).encode()})
        page.wait_for_function("document.querySelector('#import').value===''")

    upload({**package, "sha256": "0"*64})
    expect(page.locator("#notice")).to_contain_text("Check")
    require(page.evaluate("k=>localStorage.getItem(k)", store) == "[]", "Damaged package installed")
    page.evaluate("""() => {
        window.originalSet=Storage.prototype.setItem;
        Storage.prototype.setItem=()=>{throw new DOMException('Full','QuotaExceededError')};
    }""")
    upload(package)
    require(page.evaluate("k=>localStorage.getItem(k)", store) == "[]", "Partial package persisted")
    page.evaluate("() => { Storage.prototype.setItem=window.originalSet }")
    upload(package)
    expect(page.locator("#notice")).to_contain_text("Package checked")
    expect(page.locator("#details")).to_contain_text("BAŞÛR")
    upload(package)
    expect(page.locator("#routes option")).to_have_count(2)
    require(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Package overflow")
    print("Private region package checksum, quota failure, restore and idempotent retry passed")
    cached = page.evaluate("""async () => (await (await caches.open('kurdway-offline-route-shell-v3'))
        .keys()).map(r=>new URL(r.url).pathname)""")
    require(sorted(cached) == sorted(set(ASSETS) - {"/offline-routes-sw.js"}), "Unexpected cached resource")
    require(not errors, "Browser exceptions detected")
    print("Offline reload, languages, GPS lifecycle, route privacy and backup validation passed")


def main():
    with ThreadingHTTPServer(("127.0.0.1", 0), Shell) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                try:
                    exercise(browser.new_page(), f"http://127.0.0.1:{server.server_port}/offline-routes")
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
