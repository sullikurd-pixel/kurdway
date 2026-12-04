"""KURDWAY local development server. Not production-ready."""
from pathlib import Path
from contextlib import asynccontextmanager
from database import initialize
from geography import router as geography_router, init_geography
from places_catalogue import router as places_router, initialize_places
from weather import router as weather_router
from routing import router as routing_router
from admin import router as admin_router
from account import router as account_router
from customer import router as customer_router
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(app):
    initialize()
    init_geography()
    initialize_places()
    yield

app = FastAPI(lifespan=lifespan, title="KURDWAY", version="0.8.0-rc1", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

app.include_router(admin_router)
app.include_router(account_router)
app.include_router(customer_router)
app.include_router(geography_router)
app.include_router(places_router)
app.include_router(weather_router)
app.include_router(routing_router)

@app.get("/api/health")
def health():
    return {"status": "ok", "project": "KURDWAY", "mode": "local-development", "version": app.version}

@app.get("/")
def home():
    return asset("index.html")

@app.get("/maps")
def maps():
    return asset("maps.html")

@app.get("/brand-logo")
def brand_logo():
    logo=Path.home()/".kurdway"/"brand-logo.jpg"
    if logo.is_file() and not logo.is_symlink():
        return FileResponse(logo,media_type="image/jpeg",headers={"X-Content-Type-Options":"nosniff","Cache-Control":"no-cache"})
    return asset("favicon.svg")

@app.get("/favicon.ico")
def favicon():
    return asset("favicon.svg")

# V50 Outdoor UI — fixed routes, no arbitrary file access.
@app.get("/outdoor.webmanifest")
def outdoor_manifest():
    return JSONResponse(
        {
            "id": "/outdoor.html",
            "name": "KURDWAY",
            "short_name": "KURDWAY",
            "start_url": "/outdoor.html",
            "scope": "/",
            "display": "standalone",
            "theme_color": "#183d2d",
            "background_color": "#f4f6ef",
            "icons": [{"src": "/favicon.svg", "sizes": "any", "type": "image/svg+xml"}],
        },
        media_type="application/manifest+json",
    )


@app.get("/outdoor.html")
def outdoor_home():
    path = ROOT / "outdoor.html"
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="text/html", headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})

@app.get("/outdoor-photo/{region}")
def outdoor_photo(region: str):
    names = {"iq": "basur.jpg", "ir": "rojhilat.jpg", "tr": "bakur.jpg", "sy": "rojava.jpg"}
    name = names.get(region)
    if not name:
        raise HTTPException(status_code=404)
    path = ROOT / "design-assets" / "kurdistan-photos" / name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg", headers={"X-Content-Type-Options":"nosniff","Cache-Control":"no-cache"})

@app.get("/{name}")
def asset(name: str):
    if name not in {"index.html", "style.css", "app.js", "ui.js", "favicon.svg", "admin.css", "admin.js", "account.js", "customer.css", "customer-language.js", "maps.html", "maps.css", "maps.js", "maps-ui.js", "maps.webmanifest", "maps-sw.js", "places-ui.js", "route-ui.js"}:
        raise HTTPException(status_code=404)
    path = ROOT / name
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="application/manifest+json" if name == "maps.webmanifest" else None, headers={"Cache-Control":"no-cache","X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin" if name == "index.html" else "no-referrer"})
