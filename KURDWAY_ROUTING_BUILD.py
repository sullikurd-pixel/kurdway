#!/usr/bin/env python3
"""KURDWAY local routing engine setup and private preview integration.
Explicitly run engine-install to download public routing data; no GPS leaves the server.
"""
import argparse,os,sys,subprocess,shutil,math,json,time
from pathlib import Path
from urllib.request import urlopen,Request
from contextlib import closing
ROOT=Path(__file__).resolve().parent
BASE=Path.home()/".kurdway-routing"
IMAGE="ghcr.io/abrensch/brouter@sha256:8c6e3f6d187b125e8ee6eea4d60d6ab3e26f722ec352aa03aca1479fa0b52f99"
BOXES=((34.5,42,37.5,46.5),(33,44.5,38.5,48.5),(36.5,38,40.5,45),(35.5,36,37.5,42.5))
def tiles():
    return sorted({f"E{x}_N{y}.rd5" for s,w,n,e in BOXES for x in range(math.floor(w/5)*5,math.floor(e/5)*5+1,5) for y in range(math.floor(s/5)*5,math.floor(n/5)*5+1,5)})
def install_engine():
    if not shutil.which("docker"):raise SystemExit("Docker is not installed; no changes made")
    subprocess.run(["docker","info"],stdout=subprocess.DEVNULL,check=True)
    BASE.mkdir(mode=0o700,exist_ok=True)
    if BASE.is_symlink():raise SystemExit("Unsafe engine directory")
    folder=BASE/"segments4";folder.mkdir(exist_ok=True)
    if folder.is_symlink():raise SystemExit("Unsafe segment directory")
    for name in tiles():
        dest=folder/name;tmp=folder/(name+".part")
        if dest.is_symlink() or tmp.is_symlink():raise SystemExit("Unsafe segment path")
        if dest.exists() and dest.stat().st_size>1024:print("Present:",name,flush=True);continue
        print("Downloading:",name,flush=True)
        try:
            with urlopen(Request("https://brouter.de/brouter/segments4/"+name,headers={"User-Agent":"KURDWAY-local-routing/1"}),timeout=90) as r,tmp.open("wb") as f:
                size=0
                while chunk:=r.read(1024*1024):
                    size+=len(chunk)
                    if size>1024**3:raise ValueError("Segment exceeds 1 GiB")
                    f.write(chunk)
            if size<1024:raise ValueError("Incomplete segment")
            tmp.replace(dest)
        except BaseException:
            tmp.unlink(missing_ok=True);raise
    subprocess.run(["docker","pull",IMAGE],check=True)
    print("ENGINE DATA READY; start with engine-start")
def engine_start():
    folder=BASE/"segments4"
    if not all((folder/n).is_file() and (folder/n).stat().st_size>1024 for n in tiles()):raise SystemExit("Run engine-install first")
    subprocess.run(["docker","run","--rm","-d","--name","kurdway-brouter","-p","127.0.0.1:17777:17777","-v",str(folder)+":/segments4:ro","-e","MAXTHREADS=1","-e","JAVA_OPTS=-Xmx512M -DmaxRunningTime=20",IMAGE],check=True)
def probe():
    from routing import Plan,calculate_brouter
    p=Plan(points=[{"lat":36.1911,"lon":44.0092},{"lat":36.193,"lon":44.0105}],activity="walking")
    r=calculate_brouter(p)
    print(json.dumps({k:v for k,v in r.items() if k not in ("geometry","heights","instructions")},indent=2))
    print("ENGINE PROBE PASS — unverified mapped route only")
GATE=r'''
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
                    body.extend(m.get("body",b""))
                    if len(body)>8192:return await reject(scope,receive,send,413,"Route request too large")
                    if not m.get("more_body"):break
            p=Plan.model_validate_json(body)
        except (ValidationError,ValueError,TimeoutError):
            return await reject(scope,receive,send,422,"Invalid route request")
        # Dispatch to existing endpoint without credentials; validated origin translated
        # only for this fixed stateless route. All other preview paths remain unchanged.
        from routing import calculate_brouter
        from fastapi import HTTPException
        try:
            result=await asyncio.to_thread(calculate_brouter,p)
        except HTTPException as e:return await reject(scope,receive,send,e.status_code,e.detail)
        await JSONResponse(result,headers={"Cache-Control":"no-store"})(scope,receive,send)
'''
TEST=r'''
import asyncio,os
from routing_preview import route_request
def test_disabled_and_cross_origin(monkeypatch):
    async def run():
        async def receive():return {"type":"http.request","body":b"{}"}
        async def app(*a):raise AssertionError()
        for enabled,origin,status in [("0",b"",503),("1",b"https://example.org",403),("1",b"",422)]:
            monkeypatch.setenv("KURDWAY_BROUTER_ENABLED",enabled)
            out=[]
            async def send(m):out.append(m)
            scope={"type":"http","headers":[(b"origin",origin),(b"content-type",b"application/json")]}
            await route_request(app,scope,receive,send)
            assert out[0]["status"]==status
    asyncio.run(run())
'''
def build():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    p=ROOT/"platform_preview.py";old=p.read_text()
    files={ROOT/"routing_preview.py":GATE,ROOT/"test_routing_preview.py":TEST}
    marker="from routing_preview import route_request"
    if marker in old:
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("ROUTING BUILD ALREADY INSTALLED");return
    if any(f.exists() or f.is_symlink() for f in files):raise SystemExit("Existing routing files require review")
    anchor='        if scope["type"]=="http" and not preview_allowed'
    if old.count(anchor)!=1:raise SystemExit("Unexpected preview source")
    new=old.replace("from server import app","from server import app\n"+marker,1).replace(anchor,'        if scope["type"]=="http" and scope["method"]=="POST" and scope["path"]=="/api/routes/plan":\n            return await route_request(self.app,scope,receive,send)\n'+anchor,1)
    # Existing isolation test deliberately expects all other writes blocked.
    try:
        p.write_text(new)
        for f,s in files.items():f.write_text(s)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        p.write_text(old)
        for f in files:f.unlink(missing_ok=True)
        raise
    print("ROUTING BUILD PASS — engine installation separate")
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["build","tiles","engine-install","engine-start","probe"],default="build",nargs="?")
    a=parser.parse_args().action
    if a=="tiles":print("\n".join(tiles()))
    elif a=="engine-install":install_engine()
    elif a=="engine-start":engine_start()
    elif a=="probe":probe()
    else:build()
if __name__=="__main__":main()
