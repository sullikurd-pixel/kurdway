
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
