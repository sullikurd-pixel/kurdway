#!/usr/bin/env python3
"""KURDWAY consolidated platform build. Local test accounts only.
Adds private export, portal navigation, admin diagnostics and safe cloud preview.
No migration of real customer data, billing or production deployment.
"""
from pathlib import Path
from datetime import datetime,timezone
import subprocess, sys, shutil, os, tempfile
ROOT=Path(__file__).resolve().parent
MARK="KURDWAY PLATFORM BUILD 1"
def run(*args):
    subprocess.run(args,cwd=ROOT,check=True)
def patch(s,a,b):
    if s.count(a)!=1:raise RuntimeError("Unexpected source: "+a[:90])
    return s.replace(a,b,1)
EXPORT='''
# KURDWAY PLATFORM BUILD 1
@router.get("/export")
def export_account(request: Request):
    with authorized(request) as (conn,uid):
        user=dict(conn.execute("SELECT email,plan,role,created_at,email_verified_at FROM users WHERE id=?",(uid,)).fetchone())
        profile=conn.execute("SELECT display_name,language FROM customer_profiles WHERE user_id=?",(uid,)).fetchone()
        payload={"format":"KURDWAY private account export v1","account":user,
                 "profile":dict(profile) if profile else {},
                 "favorites":[r[0] for r in conn.execute("SELECT place FROM customer_favorites WHERE user_id=? ORDER BY place",(uid,))],
                 "activities":[dict(r) for r in conn.execute("SELECT title,activity_date,distance_km,elevation_m FROM customer_activities WHERE user_id=? ORDER BY id",(uid,))],
                 "account_events":[dict(r) for r in conn.execute("SELECT action,created_at FROM audit WHERE user_id=? ORDER BY id",(uid,))]}
        result=response(payload)
        result.headers["Content-Disposition"]='attachment; filename="kurdway-account.json"'
        result.headers["X-Content-Type-Options"]="nosniff"
        return result
'''
DIAGNOSTICS='''
# KURDWAY PLATFORM BUILD 1
@router.get("/api/admin/diagnostics")
def diagnostics(request: Request):
    require_admin(request)
    with closing(connect()) as conn:
        check=conn.execute("PRAGMA quick_check").fetchall()
        violations=conn.execute("PRAGMA foreign_key_check").fetchmany(10)
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        expected={"users","audit","customer_sessions","customer_profiles","customer_favorites","customer_activities"}
    return JSONResponse({"database_integrity":check==[("ok",)],"foreign_keys_ok":not violations,
                         "required_tables_present":expected.issubset(tables),"mode":"local-development",
                         "billing_connected":False,"production_ready":False},headers={"Cache-Control":"no-store"})
'''
PREVIEW='''"""Read-only Codespaces preview. Do not forward the ordinary development server."""
import os
import re
import uvicorn
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from server import app

PUBLIC=frozenset({"/","/index.html","/outdoor.html","/maps","/maps.html","/brand-logo",
                 "/favicon.ico","/favicon.svg","/style.css","/app.js","/ui.js",
                 "/maps.css","/maps.js","/maps-ui.js","/places-ui.js","/route-ui.js",
                 "/maps.webmanifest","/maps-sw.js","/api/health","/api/geography/peaks",
                 "/api/geography/places","/api/geography/search","/api/weather",
                 "/outdoor-photo/iq","/outdoor-photo/ir","/outdoor-photo/sy"})
def preview_allowed(method,path):
    return method in {"GET","HEAD"} and path in PUBLIC

class ReadOnlyPreview:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]=="http" and not preview_allowed(scope["method"],scope["path"]):
            return await JSONResponse({"detail":"Not available in read-only preview"},status_code=403,headers={"Cache-Control":"no-store"})(scope,receive,send)
        if scope["type"]=="websocket":
            return await send({"type":"websocket.close","code":1008})
        await self.app(scope,receive,send)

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
    uvicorn.run(ReadOnlyPreview(app),host="0.0.0.0",port=8782,proxy_headers=False)
if __name__=="__main__":main()
'''
TESTS='''"""Platform isolation and access control regression tests."""
import json,time
from contextlib import closing
from starlette.requests import Request
from fastapi import HTTPException
import pytest
import database
import customer
import admin
from account import digest,COOKIE
from platform_preview import preview_allowed

def request(token="",host="localhost",peer="127.0.0.1"):
    return Request({"type":"http","method":"GET","path":"/api/customer/export","headers":[(b"host",host.encode()),(b"cookie",(COOKIE+"="+token).encode())],"scheme":"http","server":("localhost",80),"client":(peer,12345),"query_string":b""})

def test_preview_deny_private():
    for path in ("/account","/admin","/member-center","/backstage-center","/api/admin/overview","/api/customer/export","/api/account/me","/database.py"):
        assert not preview_allowed("GET",path)
    assert preview_allowed("GET","/maps")
    assert not preview_allowed("POST","/api/routes/plan")

def test_forwarded_host_rejected():
    with pytest.raises(HTTPException) as exc:admin.local(request(host="demo.app.github.dev"))
    assert exc.value.status_code==403

def test_export_isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"STORE",tmp_path/".kurdway")
    database.initialize()
    with closing(database.connect()) as db,db:
        for uid,email in [(1,"one@example.com"),(2,"two@example.com")]:
            db.execute("INSERT INTO users(id,email,email_verified_at) VALUES(?,?,CURRENT_TIMESTAMP)",(uid,email))
            db.execute("INSERT INTO customer_sessions VALUES(?,?,?)",(digest("token"+str(uid)),uid,int(time.time())+600))
            db.execute("INSERT INTO customer_favorites VALUES(?,?)",(uid,"place"+str(uid)))
    result=customer.export_account(request("token1"))
    data=json.loads(result.body)
    assert data["account"]["email"]=="one@example.com"
    assert data["favorites"]==["place1"]
    assert b"two@example.com" not in result.body
    assert b"token1" not in result.body
    assert result.headers["cache-control"]=="no-store"
    with pytest.raises(HTTPException) as exc:customer.export_account(request("bad"))
    assert exc.value.status_code==401
    with closing(database.connect()) as db,db:db.execute("UPDATE users SET blocked=1 WHERE id=1")
    with pytest.raises(HTTPException) as exc:customer.export_account(request("token1"))
    assert exc.value.status_code==401
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong development branch")
    files=("admin.py","customer.py","server.py","admin.html","account.html","admin.css","customer.css","platform_preview.py","test_platform_build.py")
    old={n:(ROOT/n).read_text(encoding="utf-8") if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source path")
    if MARK in old["customer.py"]:
        run(sys.executable,"-m","pytest","-q");print("PLATFORM BUILD ALREADY INSTALLED");return
    if old["platform_preview.py"] is not None or old["test_platform_build.py"] is not None:raise SystemExit("Unexpected existing files")
    new=dict(old)
    new["admin.py"]=patch(old["admin.py"],"def local(request):\n","def local(request):\n    # KURDWAY PLATFORM BUILD 1: never trust loopback alone behind a proxy.\n    if request.url.hostname not in ('localhost','127.0.0.1','::1'):\n        raise HTTPException(403)\n")+DIAGNOSTICS
    new["customer.py"]+=EXPORT
    new["server.py"]=patch(old["server.py"],'@app.get("/{name}")','''@app.get("/member-center")
def member_center():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/account",status_code=307)

@app.get("/backstage-center")
def backstage_center():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/admin",status_code=307)

@app.get("/{name}")''')
    new["account.html"]=patch(old["account.html"],"<p>Local preview. Use synthetic data only.</p>","<h3>Privacy and your data</h3><p>Download your own account, saved places, activity history and account events. The export contains private data; store it securely.</p><a class=\"platform-action\" href=\"/api/customer/export\" download>Download my data (JSON)</a><p>Local preview. Use synthetic data only.</p>")
    new["account.html"]=new["account.html"].replace('href="/">Explore map','href="/outdoor.html#home">Explore map')
    new["admin.html"]=patch(old["admin.html"],"<h2>System & security</h2>","<h2>System & security</h2><p><a class=\"platform-action\" href=\"/api/admin/diagnostics\">Run database integrity diagnostics (JSON)</a></p>")
    new["admin.html"]=new["admin.html"].replace("OWNER CONSOLE","ADMIN BACKSTAGE")
    new["admin.css"]+="""
 /* KURDWAY PLATFORM BUILD 1 */
 .platform-action{display:inline-block;background:#202e5c;color:white;padding:12px 18px;border-radius:10px;text-decoration:none;font-weight:650;min-height:44px}
 .platform-action:focus-visible{outline:3px solid #e8bc5c;outline-offset:3px}
 @media(max-width:720px){.platform-action{max-width:100%;overflow-wrap:anywhere}}
 """
    new["customer.css"]+="""
 /* KURDWAY PLATFORM BUILD 1 */
 body{background:#f5f6fa}
 #overview .chartcard{background:#202e5c}
 #overview .chartcard a{color:#ffdb65}
 #customer-nav button.active{background:#202e5c;color:white;border-color:#ffdb65}
 .customer-view article{border-radius:15px}
 """
    for name in ("admin.css","customer.css"):
        new[name]="\n".join(line.rstrip() for line in new[name].splitlines()).rstrip()+"\n"
    new["platform_preview.py"]=PREVIEW
    new["test_platform_build.py"]=TESTS
    backup=Path.home()/"kurdway-backups"/("PLATFORM-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for n,s in old.items():
        if s is not None:shutil.copy2(ROOT/n,backup/n)
    print("BACKUP:",backup,flush=True)
    try:
        for n,s in new.items():
            (ROOT/n).write_text(s,encoding="utf-8")
            if n.endswith(".py"):compile(s,n,"exec")
        run(sys.executable,"-m","pytest","-q")
        run("git","diff","--check")
    except BaseException:
        for n,s in old.items():
            if s is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(s,encoding="utf-8")
        print("PLATFORM BUILD FAILED — source restored",file=sys.stderr)
        raise
    print("PLATFORM BUILD PASS — review source diff before commit")
    print("Restart server with platform_preview.py for read-only Codespaces preview.")
if __name__=="__main__":main()
