"""KURDWAY local development server. Not production-ready."""
from pathlib import Path
from contextlib import asynccontextmanager
from database import initialize
from geo_expansion import router as expansion_router, init_expansion
from community import router as community_router, init_community
from geography import router as geography_router, init_geography
from places_catalogue import router as places_router, initialize_places
from weather import router as weather_router
from routing import router as routing_router
from api_access import router as member_router
from admin import router as admin_router
from account import router as account_router
from customer import router as customer_router
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(app):
    initialize()
    init_geography()
    initialize_places()
    init_community()
    init_expansion()
    yield

app = FastAPI(lifespan=lifespan, title="KURDWAY", version="0.8.0-rc1", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

app.include_router(admin_router)
app.include_router(account_router)
app.include_router(customer_router)
app.include_router(community_router)
app.include_router(expansion_router)
app.include_router(geography_router)
from geographic_search import router as search_router
app.include_router(search_router)
app.include_router(places_router)
app.include_router(weather_router)
app.include_router(routing_router)
app.include_router(member_router)
from trail_catalogue import router as trail_router
app.include_router(trail_router)

@app.get("/api/health")
def health():
    return {"status": "ok", "project": "KURDWAY", "mode": "local-development", "version": app.version}

@app.get("/")
def home():
    return outdoor_home()

@app.get("/maps")
def maps():
    return asset("maps.html")

@app.get("/brand-logo")
def brand_logo():
    logo=ROOT/"design-assets"/"branding"/"kurdway-en.jpg"
    if not logo.is_file():logo=Path.home()/".kurdway"/"brand-logo.jpg"
    if logo.is_file() and not logo.is_symlink():
        return FileResponse(logo,media_type="image/jpeg",headers={"X-Content-Type-Options":"nosniff","Cache-Control":"no-cache"})
    return asset("favicon.svg")

@app.get("/favicon.ico")
def favicon():
    return asset("favicon.svg")

# V50 Outdoor UI — fixed routes, no arbitrary file access.
@app.get("/outdoor.html")
def outdoor_home():
    path = ROOT / "outdoor.html"
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="text/html", headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})

@app.get("/outdoor-photo/{region}")
def outdoor_photo(region: str):
    names = {"iq": "basur.jpg", "ir": "rojhilat.jpg", "sy": "rojava.jpg", "tr": "bakur.jpg"}
    name = names.get(region)
    if not name:
        raise HTTPException(status_code=404)
    path = ROOT / "design-assets" / "kurdistan-photos" / name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg", headers={"X-Content-Type-Options":"nosniff","Cache-Control":"no-cache"})

@app.get("/member-center")
def member_center():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/account",status_code=307)

@app.get("/backstage-center")
def backstage_center():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/admin",status_code=307)

@app.get("/media-studio")
def media_studio():
    path=ROOT/"media-studio.html"
    if not path.is_file() or path.is_symlink():raise HTTPException(404)
    return FileResponse(path,media_type="text/html",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src blob:; connect-src 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

@app.get("/offline-routes")
def offline_routes():
    path=ROOT/"offline-routes.html"
    if not path.is_file() or path.is_symlink():raise HTTPException(404)
    return FileResponse(path,media_type="text/html",headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'none'; worker-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

@app.get("/figma-ui/{name}")
def figma_ui(name: str):
    if name not in ['arrow.svg', 'back-arrow.svg', 'back-circle.svg', 'bell.svg', 'equipment.png', 'explore-nav.svg', 'food.png', 'games.png', 'heart.png', 'hero-hiker.svg', 'hero-landscape.svg', 'hero-mask.svg', 'hike.png', 'home-nav.svg', 'instructors.png', 'map-marker.png', 'menu.svg', 'stay.png', 'tracks.png']:raise HTTPException(404)
    path=ROOT/"design-assets"/"figma-ui"/name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise HTTPException(404)
    return FileResponse(path,headers={"X-Content-Type-Options":"nosniff","Content-Security-Policy":"default-src 'none'; sandbox","Cache-Control":"no-cache"})

@app.get("/outdoor-image/{name}")
def outdoor_image(name: str):
    if name not in ['qendil-480.webp', 'qendil-960.webp', 'bakur-480.webp', 'bakur-960.webp', 'basur-480.webp', 'basur-960.webp', 'rojhilat-480.webp', 'rojhilat-960.webp', 'rojava-480.webp', 'rojava-960.webp']:raise HTTPException(404)
    path=ROOT/"design-assets"/"kurdistan-photos"/name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise HTTPException(404)
    return FileResponse(path,media_type="image/webp",headers={"Cache-Control":"public, max-age=86400","X-Content-Type-Options":"nosniff","X-Robots-Tag":"noindex"})

@app.get("/robots.txt")
def robots():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse("User-agent: *\nDisallow: /\n",headers={"Cache-Control":"no-store"})


@app.get("/photo-credits")
def photo_credits():
    path = ROOT / "photo-credits.html"
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404)
    return FileResponse(
        path,
        media_type="text/html",
        headers={
            "Cache-Control": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "X-Robots-Tag": "noindex, nofollow",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy":
                "default-src 'none'; "
                "style-src 'unsafe-inline'; "
                "base-uri 'none'; "
                "frame-ancestors 'none'; "
                "form-action 'none'"
        }
    )

@app.get("/{name}")
def asset(name: str):
    if name not in {"index.html", "style.css", "app.js", "ui.js", "favicon.svg", "admin.css", "admin.js", "account.js", "customer.css", "customer-language.js", "community.js", "community.css", "media-studio.js", "media-studio.css", "offline-routes.js", "offline-routes.css", "offline-routes-sw.js", "map-expansion.js", "maps.html", "maps.css", "maps.js", "maps-ui.js", "maps.webmanifest", "maps-sw.js", "places-ui.js", "route-ui.js", "smart-navigation.js", "live-navigation.js", "navigation-eta.js", "elevation-navigation.js"}:
        raise HTTPException(status_code=404)
    path = ROOT / name
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="application/manifest+json" if name == "maps.webmanifest" else None, headers={"Cache-Control":"no-cache","X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin" if name == "index.html" else "no-referrer"})
