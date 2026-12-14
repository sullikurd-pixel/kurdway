"""Read-only Codespaces preview. Do not forward the ordinary development server."""
import os
import re
import uvicorn
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from server import app
from routing_preview import route_request

PUBLIC=frozenset({'/photo-credits','/outdoor-image/qendil-480.webp','/outdoor-image/qendil-960.webp','/outdoor-image/bakur-480.webp','/outdoor-image/bakur-960.webp','/outdoor-image/basur-480.webp','/outdoor-image/basur-960.webp','/outdoor-image/rojhilat-480.webp','/outdoor-image/rojhilat-960.webp','/outdoor-image/rojava-480.webp','/outdoor-image/rojava-960.webp','/robots.txt','/figma-ui/arrow.svg','/figma-ui/back-arrow.svg','/figma-ui/back-circle.svg','/figma-ui/bell.svg','/figma-ui/equipment.png','/figma-ui/explore-nav.svg','/figma-ui/food.png','/figma-ui/games.png','/figma-ui/heart.png','/figma-ui/hero-hiker.svg','/figma-ui/hero-landscape.svg','/figma-ui/hero-mask.svg','/figma-ui/hike.png','/figma-ui/home-nav.svg','/figma-ui/instructors.png','/figma-ui/map-marker.png','/figma-ui/menu.svg','/figma-ui/stay.png','/figma-ui/tracks.png',"/map-expansion.js","/api/geography/expansion","/api/geography/expansion/coverage","/offline-routes","/offline-routes.js","/offline-routes.css","/offline-routes-sw.js","/media-studio","/media-studio.js","/media-studio.css","/","/index.html","/outdoor.html","/maps","/maps.html","/brand-logo",
                 "/favicon.ico","/favicon.svg","/style.css","/app.js","/ui.js",
                 "/maps.css","/maps.js","/maps-ui.js","/places-ui.js","/route-ui.js","/smart-navigation.js","/live-navigation.js","/navigation-eta.js","/elevation-navigation.js",
                 "/maps.webmanifest","/maps-sw.js","/api/health","/api/geography/peaks",
                 "/api/geography/places","/api/geography/places/viewport","/api/geography/atlas-coverage","/api/geography/search","/api/geography/coverage", "/api/trails/status","/api/weather",
                 "/outdoor-photo/iq","/outdoor-photo/ir","/outdoor-photo/sy","/outdoor-photo/tr"})
def preview_allowed(method,path):
    return method in {"GET","HEAD"} and path in PUBLIC

class ReadOnlyPreview:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]=="http" and scope["method"]=="POST" and scope["path"]=="/api/routes/plan":
            return await route_request(self.app,scope,receive,send)
        if scope["type"]=="http" and not preview_allowed(scope["method"],scope["path"]):
            return await JSONResponse({"detail":"Not available in read-only preview"},status_code=403,headers={"Cache-Control":"no-store"})(scope,receive,send)
        if scope["type"]=="websocket":
            return await send({"type":"websocket.close","code":1008})
        async def preview_send(message):
            if message["type"]=="http.response.start":
                message=dict(message)
                message["headers"]=[(k,v) for k,v in message.get("headers",[]) if k.lower()!=b"x-robots-tag"]+[(b"x-robots-tag",b"noindex, nofollow")]
            await send(message)
        await self.app(scope,receive,preview_send)

def main():
    name=os.environ.get("CODESPACE_NAME","")
    domain=os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN","app.github.dev")
    if not re.fullmatch(r"[a-z0-9-]+",name) or not re.fullmatch(r"[a-z0-9.-]+",domain):
        raise SystemExit("Run this launcher inside Codespaces.")
    host=name+"-8782."+domain
    for middleware in app.user_middleware:
        if middleware.cls is TrustedHostMiddleware:
            middleware.kwargs["allowed_hosts"]=["localhost","127.0.0.1",host]
    print("PRIVATE port only. Admin, accounts and writes disabled in preview.",flush=True)
    uvicorn.run(ReadOnlyPreview(app),host="127.0.0.1",port=8782,proxy_headers=False,access_log=False)
if __name__=="__main__":main()
