
import json,time
from contextlib import closing
import pytest
import database,community
from account import digest,COOKIE
from starlette.requests import Request
from fastapi import HTTPException
def req(uid,method="GET",path="/api/community/feed"):
    return Request({"type":"http","method":method,"path":path,"headers":[(b"host",b"localhost"),(b"origin",b"http://localhost"),(b"cookie",(COOKIE+"=t"+str(uid)).encode())],"scheme":"http","server":("localhost",80),"client":("127.0.0.1",1234),"query_string":b""})
def test_moderation_and_isolation(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"STORE",tmp_path/".kurdway")
    database.initialize();community.init_community()
    with closing(database.connect()) as db,db:
        for i in (1,2):
            db.execute("INSERT INTO users(id,email,email_verified_at) VALUES(?,?,CURRENT_TIMESTAMP)",(i,str(i)+"@example.com"))
            db.execute("INSERT INTO customer_sessions VALUES(?,?,?)",(digest("t"+str(i)),i,int(time.time())+600))
    p=json.loads(community.submit(community.Text(body="Test trail"),req(1,"POST")).body)
    assert p["state"]=="pending"
    assert json.loads(community.feed(req(2)).body)["posts"]==[]
    with pytest.raises(HTTPException):community.withdraw(p["id"],req(2,"DELETE"))
    with closing(database.connect()) as db,db:db.execute("UPDATE community_posts SET state='approved' WHERE id=?",(p["id"],))
    assert len(json.loads(community.feed(req(2)).body)["posts"])==1
    community.relation(community.Relation(target=1,enabled=True),req(2,"POST","/api/community/block"))
    assert json.loads(community.feed(req(2)).body)["posts"]==[]
    with pytest.raises(HTTPException):community.feed(req(3))
