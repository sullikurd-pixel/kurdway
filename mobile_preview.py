"""Temporary LAN map preview. Never exposes accounts, admin or database access."""
import argparse
import ipaddress
import json
from pathlib import Path
from urllib.request import urlopen
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

ROOT = Path(__file__).resolve().parent
SOURCE = "http://127.0.0.1:8772/api/geography/peaks"
MAX_BYTES = 16 * 1024 * 1024
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
           "Referrer-Policy": "no-referrer", "Permissions-Policy": "geolocation=()"}

def snapshot():
    with urlopen(SOURCE, timeout=10) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Catalogue too large")
    data = json.loads(raw)
    if data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise ValueError("Invalid catalogue")
    return json.dumps(data, ensure_ascii=False).encode("utf-8")

def create_app(host, catalogue):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[host])
    @app.get("/")
    @app.get("/maps")
    def maps():
        html = (ROOT / "maps.html").read_text(encoding="utf-8")
        html = html.replace("Private GPS preview", "Mobile map preview — GPS disabled on HTTP")
        html = html.replace('href="/#map"', 'href="/maps"').replace('Open original 2D map', 'Reload preview')
        return HTMLResponse(html, headers=HEADERS)
    @app.get("/api/geography/peaks")
    def peaks():
        return Response(catalogue, media_type="application/json", headers=HEADERS)
    @app.get("/{name}")
    def asset(name):
        filenames = {"maps.js": "maps.js", "maps.css": "maps.css", "maps-ui.js": "maps-ui.js", "maps.webmanifest": "maps.webmanifest", "favicon.svg": "favicon.svg", "brand-logo": "favicon.svg"}
        if name not in filenames:
            raise HTTPException(404)
        return FileResponse(ROOT / filenames[name], media_type="application/manifest+json" if name == "maps.webmanifest" else None, headers=HEADERS)
    return app

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    args = parser.parse_args()
    address = ipaddress.IPv4Address(args.host)
    if not any(address in ipaddress.IPv4Network(net) for net in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        parser.error("Use a private LAN IPv4 address only")
    host = str(address)
    app = create_app(host, snapshot())
    print(f"Open http://{host}:8773/maps on the phone. Ctrl+C stops preview.", flush=True)
    uvicorn.run(app, host=host, port=8773, proxy_headers=False, access_log=False)

if __name__ == "__main__":
    main()
