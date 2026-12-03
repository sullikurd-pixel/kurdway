#!/usr/bin/env python3
"""Community foundation for local synthetic accounts; human moderation required."""
from pathlib import Path
from datetime import datetime,timezone
import subprocess,sys,shutil
ROOT=Path(__file__).resolve().parent
MODULE=r'''
"""Authenticated, moderation-first text community. No public media or messaging."""
from contextlib import closing
from typing import Literal
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field
from database import connect
from customer import authorized
from account import response
from admin import require_admin,page,local
router=APIRouter()
def init_community():
    with closing(connect()) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS community_posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, author INTEGER NOT NULL REFERENCES users(id),
            body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending'
            CHECK(state IN ('pending','approved','rejected','withdrawn')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("""CREATE TABLE IF NOT EXISTS community_blocks(
            owner INTEGER NOT NULL REFERENCES users(id), target INTEGER NOT NULL REFERENCES users(id),
            PRIMARY KEY(owner,target),CHECK(owner<>target))""")
        db.execute("""CREATE TABLE IF NOT EXISTS community_follows(
            owner INTEGER NOT NULL REFERENCES users(id), target INTEGER NOT NULL REFERENCES users(id),
            PRIMARY KEY(owner,target),CHECK(owner<>target))""")
        db.execute("""CREATE TABLE IF NOT EXISTS community_reports(
            id INTEGER PRIMARY KEY AUTOINCREMENT, reporter INTEGER NOT NULL REFERENCES users(id),
            post INTEGER NOT NULL REFERENCES community_posts(id), reason TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(reporter,post))""")
        db.execute("CREATE INDEX IF NOT EXISTS community_feed ON community_posts(state,id)")
class Text(BaseModel):
    body:str=Field(min_length=1,max_length=2000)
class Decision(BaseModel):
    state:Literal["approved","rejected"]
class Relation(BaseModel):
    target:int=Field(gt=0)
    enabled:bool
class Report(BaseModel):
    reason:Literal["harassment","privacy","unsafe","spam","other"]
def visible(db,uid,pid):
    return db.execute("""SELECT p.id,p.author FROM community_posts p JOIN users u ON u.id=p.author
        WHERE p.id=? AND p.state='approved' AND u.blocked=0 AND u.role='user'
        AND NOT EXISTS(SELECT 1 FROM community_blocks b WHERE
        (b.owner=? AND b.target=p.author) OR (b.target=? AND b.owner=p.author))""",(pid,uid,uid)).fetchone()
@router.get("/community")
def community_page(request:Request):
    local(request)
    return page("community.html")
@router.get("/api/community/feed")
def feed(request:Request):
    with authorized(request) as (db,uid):
        rows=db.execute("""SELECT p.id,p.author,p.body,p.created_at,
          COALESCE(NULLIF(cp.display_name,''),'Member') AS name,
          EXISTS(SELECT 1 FROM community_follows f WHERE f.owner=? AND f.target=p.author) AS following
          FROM community_posts p JOIN users u ON u.id=p.author
          LEFT JOIN customer_profiles cp ON cp.user_id=p.author
          WHERE p.state='approved' AND u.blocked=0 AND u.role='user'
          AND NOT EXISTS(SELECT 1 FROM community_blocks b WHERE
          (b.owner=? AND b.target=p.author) OR (b.target=? AND b.owner=p.author))
          ORDER BY p.id DESC LIMIT 100""",(uid,uid,uid))
        return response({"member_id":uid,"posts":[dict(r) for r in rows]})
@router.get("/api/community/mine")
def mine(request:Request):
    with authorized(request) as (db,uid):
        return response({"posts":[dict(r) for r in db.execute("SELECT id,body,state,created_at FROM community_posts WHERE author=? ORDER BY id DESC LIMIT 100",(uid,))]})
@router.post("/api/community/posts")
def submit(body:Text,request:Request):
    value=body.body.strip()
    if not value:raise HTTPException(422,"Empty post")
    with authorized(request) as (db,uid):
        if db.execute("SELECT count(*) FROM community_posts WHERE author=? AND created_at>=datetime('now','-1 day')",(uid,)).fetchone()[0]>=20:raise HTTPException(429,"Daily submission limit")
        cur=db.execute("INSERT INTO community_posts(author,body) VALUES(?,?)",(uid,value))
        return response({"id":cur.lastrowid,"state":"pending"})
@router.delete("/api/community/posts/{pid}")
def withdraw(pid:int,request:Request):
    with authorized(request) as (db,uid):
        if db.execute("UPDATE community_posts SET state='withdrawn',body='' WHERE id=? AND author=?",(pid,uid)).rowcount!=1:raise HTTPException(404)
        return response({"ok":True})
@router.post("/api/community/posts/{pid}/report")
def report(pid:int,body:Report,request:Request):
    with authorized(request) as (db,uid):
        row=visible(db,uid,pid)
        if not row or row["author"]==uid:raise HTTPException(404)
        db.execute("INSERT OR IGNORE INTO community_reports(reporter,post,reason) VALUES(?,?,?)",(uid,pid,body.reason))
        return response({"ok":True})
@router.post("/api/community/block")
@router.post("/api/community/follow")
def relation(body:Relation,request:Request):
    with authorized(request) as (db,uid):
        if body.target==uid or not db.execute("SELECT 1 FROM users WHERE id=? AND role='user' AND blocked=0",(body.target,)).fetchone():raise HTTPException(404)
        block=request.url.path.endswith("/block")
        table="community_blocks" if block else "community_follows"
        if body.enabled:
            if not block and db.execute("SELECT 1 FROM community_blocks WHERE (owner=? AND target=?) OR (owner=? AND target=?)",(uid,body.target,body.target,uid)).fetchone():raise HTTPException(403)
            db.execute(f"INSERT OR IGNORE INTO {table}(owner,target) VALUES(?,?)",(uid,body.target))
            if block:db.execute("DELETE FROM community_follows WHERE (owner=? AND target=?) OR (owner=? AND target=?)",(uid,body.target,body.target,uid))
        else:db.execute(f"DELETE FROM {table} WHERE owner=? AND target=?",(uid,body.target))
        return response({"ok":True})
@router.get("/api/community/blocks")
def blocks(request:Request):
    with authorized(request) as (db,uid):
        return response({"targets":[r[0] for r in db.execute("SELECT target FROM community_blocks WHERE owner=?",(uid,))]})
@router.get("/api/admin/community")
def queue(request:Request):
    require_admin(request)
    with closing(connect()) as db:
        db.row_factory=__import__("sqlite3").Row
        rows=db.execute("""SELECT p.id,p.body,p.state,p.created_at,
          (SELECT count(*) FROM community_reports r WHERE r.post=p.id) AS reports
          FROM community_posts p WHERE p.state='pending' OR
          (p.state='approved' AND EXISTS(SELECT 1 FROM community_reports r WHERE r.post=p.id))
          ORDER BY p.id LIMIT 100""")
        return response({"queue":[dict(r) for r in rows]})
@router.post("/api/admin/community/{pid}")
def moderate(pid:int,body:Decision,request:Request):
    require_admin(request)
    with closing(connect()) as db,db:
        if db.execute("UPDATE community_posts SET state=? WHERE id=? AND state IN ('pending','approved','rejected')",(body.state,pid)).rowcount!=1:raise HTTPException(404)
        db.execute("INSERT INTO audit(action,user_id) VALUES(?,NULL)",("community_"+body.state,))
        if body.state=="approved":db.execute("DELETE FROM community_reports WHERE post=?",(pid,))
    return response({"ok":True})
'''
HTML=r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>KURDWAY Community</title><link rel="stylesheet" href="/customer.css"><link rel="stylesheet" href="/community.css"></head><body><main><header><a href="/outdoor.html#home">KURDWAY · by Sulli Kurd</a><a href="/account">My account</a></header><h1>Community</h1><p>Local test workspace. Never enter private information or real customer data. All posts need owner review before appearing in the feed.</p><p id="status" role="status"></p><section id="workspace" hidden><form id="compose"><label for="body">Share a trail experience</label><textarea id="body" required maxlength="2000" rows="5"></textarea><button>Submit for review</button></form><h2>Discover community</h2><button id="refresh">Refresh feed</button><div id="feed"></div><h2>My submissions</h2><div id="mine"></div><h2>Blocked members</h2><div id="blocks"></div></section></main><script src="/community.js"></script></body></html>'''
CSS=r'''*{box-sizing:border-box}body{margin:0;background:#f5f6fa;color:#202e5c;font:16px system-ui,sans-serif}main{max-width:780px;padding:20px;margin:auto}header{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}a{color:#202e5c}article,form{padding:18px;border:1px solid #dce1ed;border-radius:16px;background:white;margin:12px 0}textarea{width:100%;display:block;font:inherit;margin:10px 0}button{font:inherit;min-height:44px;background:#202e5c;color:white;border:0;border-radius:9px;padding:9px 14px;margin:4px;cursor:pointer}p{overflow-wrap:anywhere;white-space:pre-wrap}[hidden]{display:none!important}button:focus-visible,a:focus-visible{outline:3px solid #e6b849;outline-offset:3px}'''
JS=r''' 'use strict';
const by=id=>document.getElementById(id);
const mk=(tag,text)=>{const e=document.createElement(tag);e.textContent=text;return e};
async function api(path,method='GET',data){const r=await fetch('/api/community/'+path,{method,cache:'no-store',headers:data?{'Content-Type':'application/json'}:{},body:data?JSON.stringify(data):undefined});if(!r.ok)throw Error(r.status===401?'Sign in at My account.':'Request failed ('+r.status+')');return r.json()}
function action(label,fn){const b=mk('button',label);b.type='button';b.onclick=async()=>{b.disabled=true;try{await fn();await load()}catch(e){by('status').textContent=e.message}finally{b.disabled=false}};return b}
async function load(){try{const [f,m,b]=await Promise.all([api('feed'),api('mine'),api('blocks')]);by('workspace').hidden=false;by('status').textContent='Local community';by('feed').replaceChildren();by('mine').replaceChildren();by('blocks').replaceChildren();
for(const p of f.posts){const a=mk('article','');a.append(mk('strong',p.name),mk('p',p.body),mk('small',p.created_at+' UTC'));if(p.author!==f.member_id){a.append(action(p.following?'Unfollow':'Follow',()=>api('follow','POST',{target:p.author,enabled:!p.following})),action('Block',()=>api('block','POST',{target:p.author,enabled:true})),action('Report',()=>api('posts/'+p.id+'/report','POST',{reason:'other'})))}by('feed').append(a)}
if(!f.posts.length)by('feed').append(mk('p','No approved posts yet.'));
for(const p of m.posts){const a=mk('article','');a.append(mk('strong',p.state),mk('p',p.body));if(p.state!=='withdrawn')a.append(action('Withdraw',()=>confirm('Withdraw this post?')?api('posts/'+p.id,'DELETE'):Promise.resolve()));by('mine').append(a)}
for(const id of b.targets)by('blocks').append(action('Unblock member '+id,()=>api('block','POST',{target:id,enabled:false})));
}catch(e){by('workspace').hidden=true;by('status').textContent=e.message}}
by('compose').onsubmit=async e=>{e.preventDefault();try{await api('posts','POST',{body:by('body').value});by('body').value='';await load()}catch(e){by('status').textContent=e.message}};
by('refresh').onclick=load;load();
'''
ADMINJS=r'''
// Community moderation, explicit owner decisions only.
(()=>{const root=document.getElementById('communityQueue'),button=document.getElementById('communityRefresh');if(!root||!button)return;
async function load(){root.textContent='Loading…';try{const r=await fetch('/api/admin/community',{cache:'no-store'});if(!r.ok)throw Error('Owner session required');const d=await r.json();root.replaceChildren();for(const p of d.queue){const a=document.createElement('article'),t=document.createElement('p');t.textContent=p.body;a.append(t);const meta=document.createElement('p');meta.textContent=p.state+' · Reports: '+p.reports;a.append(meta);for(const state of ['approved','rejected']){const b=document.createElement('button');b.textContent=state==='approved'?'Approve':'Reject';b.onclick=async()=>{if(!confirm('Set post '+p.id+' to '+state+'?'))return;b.disabled=true;try{const r=await fetch('/api/admin/community/'+p.id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({state})});if(!r.ok)throw Error('Decision failed');await load()}catch(e){alert(e.message)}finally{b.disabled=false}};a.append(b)}root.append(a)}if(!d.queue.length)root.textContent='No pending or reported posts.'}catch(e){root.textContent=e.message}}
button.onclick=load;document.getElementById('logout')?.addEventListener('click',()=>root.replaceChildren());
})();
'''
TEST=r'''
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
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    files=("server.py","admin.html","admin.js","account.html","outdoor.html","community.py","community.html","community.css","community.js","test_community_build.py")
    old={n:(ROOT/n).read_text() if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source")
    if old["community.py"] is not None:
        if "app.include_router(community_router)" not in old["server.py"]:raise SystemExit("Partial installation, review first")
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("COMMUNITY ALREADY INSTALLED");return
    if any(old[n] is not None for n in files[6:]):raise SystemExit("Existing community assets require review")
    new=dict(old)
    new.update({"community.py":MODULE,"community.html":HTML,"community.css":CSS,"community.js":JS,"test_community_build.py":TEST})
    s=old["server.py"].replace("from database import initialize","from database import initialize\nfrom community import router as community_router, init_community",1).replace("    initialize_places()\n","    initialize_places()\n    init_community()\n",1).replace("app.include_router(customer_router)","app.include_router(customer_router)\napp.include_router(community_router)",1).replace('"customer-language.js",','"customer-language.js", "community.js", "community.css",',1)
    if "app.include_router(community_router)" not in s:raise SystemExit("Unexpected server")
    new["server.py"]=s
    new["admin.html"]=old["admin.html"].replace("<h2>System & security</h2>","<h2>System & security</h2><article><h3>Community moderation</h3><button id=\"communityRefresh\">Load review queue</button><div id=\"communityQueue\"></div></article>",1)
    new["admin.js"]=old["admin.js"]+"\n"+ADMINJS
    new["account.html"]=old["account.html"].replace('<h3>Your next adventure</h3>','<h3>Your next adventure</h3><p><a href="/community">Community workspace</a></p>',1)
    new["outdoor.html"]=old["outdoor.html"].replace('href="/#community"','href="/community"')
    backup=Path.home()/"kurdway-backups"/("COMMUNITY-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for n,v in old.items():
        if v is not None:shutil.copy2(ROOT/n,backup/n)
    try:
        for n,v in new.items():
            (ROOT/n).write_text(v.rstrip()+"\n",encoding="utf-8")
            if n.endswith(".py"):compile(v,n,"exec")
        for n in ("community.js","admin.js"):subprocess.run(["node","--check",n],cwd=ROOT,check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for n,v in old.items():
            if v is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(v)
        print("COMMUNITY FAILED — source restored",file=sys.stderr);raise
    print("COMMUNITY BUILD PASS — local test only; restart server for schema initialization")
    print("No public posting, media, private messaging or automatic moderation enabled.")
if __name__=="__main__":main()
