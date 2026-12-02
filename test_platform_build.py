"""Platform isolation and access control regression tests."""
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
