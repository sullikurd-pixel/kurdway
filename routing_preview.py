
"""Allow only bounded stateless routing requests in the private preview."""
import asyncio,json,os,re
from fastapi.responses import JSONResponse
from routing import Plan
from pydantic import ValidationError
gate=asyncio.Semaphore(1)
async def reject(scope,receive,send,status,message):
    await JSONResponse({"detail":message},status_code=status,headers={"Cache-Control":"no-store"})(scope,receive,send)
async def route_request(app,scope,receive,send):
    if os.environ.get("KURDWAY_BROUTER_ENABLED")!="1":
        return await reject(scope,receive,send,503,"Local routing engine not enabled")
    headers=dict(scope.get("headers",[]))
    host=headers.get(b"host",b"").decode("ascii","ignore")
    origin=headers.get(b"origin",b"").decode("ascii","ignore")
    name=os.environ.get("CODESPACE_NAME","")
    domain=os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN","app.github.dev")
    expected=name+"-8782."+domain
    allowed={"http://127.0.0.1:8782","http://localhost:8782"}
    if name and re.fullmatch(r"[a-z0-9-]+",name) and re.fullmatch(r"[a-z0-9.-]+",domain):
        allowed.add("https://"+expected)
    if origin and origin not in allowed:
        return await reject(scope,receive,send,403,"Cross-origin routing denied")
    if headers.get(b"content-type",b"").split(b";")[0]!=b"application/json":
        return await reject(scope,receive,send,415,"JSON required")
    if gate.locked():return await reject(scope,receive,send,429,"Routing busy")
    async with gate:
        body=bytearray()
        try:
            async with asyncio.timeout(5):
                while True:
                    m=await receive()
                    if m["type"]!="http.request":return
                    part=m.get("body",b"")
                    if len(body)+len(part)>8192:return await reject(scope,receive,send,413,"Route request too large")
                    body.extend(part)
                    if not m.get("more_body"):break
            p=Plan.model_validate_json(body)
        except (ValidationError,ValueError,TimeoutError):
            return await reject(scope,receive,send,422,"Invalid route request")
        # A forwarded read-only preview has no member authentication boundary.
        # It must never bypass the local member router, even for a valid Plan.
        return await reject(scope,receive,send,403,"access_denied")
