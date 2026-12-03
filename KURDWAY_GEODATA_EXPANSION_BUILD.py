#!/usr/bin/env python3
"""Public OSM expansion transfer and bounded GeoJSON API; no member data."""
import argparse,json,math,sqlite3,sys,subprocess,shutil
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
REGIONS={"iq","ir","tr","sy"}
CATEGORIES=set("cave_entrance spring hot_spring valley glacier mountain_range water waterfall river stream lake viewpoint museum camp_site alpine_hut wilderness_hut attraction picnic_site guest_house hospital police parking toilets drinking_water shelter castle fort archaeological_site ruins monument memorial building reservoir wetland forest peak saddle natural tourism historic amenity".split())
KEYS=set("name name:en name:ckb name:ku name:kmr name:fa name:ar name:tr alt_name ele natural water waterway tourism historic amenity access intermittent seasonal".split())
LIMIT=200000
def tags(raw):
    t=json.loads(raw) if isinstance(raw,str) else raw
    if not isinstance(t,dict):raise ValueError("Invalid tags")
    if t.get("access") in ("private","no"):raise ValueError("Restricted")
    return {k:v[:300] for k,v in t.items() if k in KEYS and isinstance(v,str)}
def point(p):
    if not isinstance(p,(list,tuple)) or len(p)!=2:raise ValueError("Invalid point")
    x,y=p
    if type(x) not in (int,float) or type(y) not in (int,float) or not math.isfinite(x) or not math.isfinite(y) or abs(x)>180 or abs(y)>90:raise ValueError("Invalid coordinate")
    return [x,y]
def geometry(raw):
    g=json.loads(raw) if isinstance(raw,str) else raw
    if not isinstance(g,dict):raise ValueError("Invalid geometry")
    t=g.get("type");c=g.get("coordinates")
    def line(v,ring=False):
        if not isinstance(v,list) or not (4 if ring else 2)<=len(v)<=30000:raise ValueError("Invalid line")
        a=[point(p) for p in v]
        if ring and a[0]!=a[-1]:raise ValueError("Unclosed ring")
        return a
    if t=="Point":c=point(c)
    elif t=="LineString":c=line(c)
    elif t=="Polygon":
        if not isinstance(c,list) or not 1<=len(c)<=100:raise ValueError("Invalid polygon")
        c=[line(r,True) for r in c]
    elif t=="MultiLineString":
        if not isinstance(c,list) or not 1<=len(c)<=100:raise ValueError("Invalid multiline")
        c=[line(r) for r in c]
    elif t=="MultiPolygon":
        if not isinstance(c,list) or not 1<=len(c)<=100:raise ValueError("Invalid multipolygon")
        if any(not isinstance(p,list) or not 1<=len(p)<=100 for p in c):raise ValueError("Invalid polygon")
        c=[[line(r,True) for r in p] for p in c]
    else:raise ValueError("Unsupported geometry")
    return {"type":t,"coordinates":c}
def vertices(g):
    c=g["coordinates"];t=g["type"]
    if t=="Point":yield c
    elif t=="LineString":yield from c
    elif t in ("Polygon","MultiLineString"):
        for l in c:yield from l
    else:
        for p in c:
            for l in p:yield from l
def clean(r,typ,i,k,g,t):
    if r not in REGIONS or typ not in ("node","way","relation") or type(i)!=int or not 0<i<2**63 or k not in CATEGORIES:raise ValueError("Invalid identity/category")
    g=geometry(g);t=tags(t)
    pts=list(vertices(g))
    if not pts or len(pts)>30000:raise ValueError("Too many vertices")
    return [r,typ,i,k,g,t]
def export(src,out):
    if not src.is_file() or src.is_symlink() or out.exists() or out.is_symlink():raise ValueError("Check paths; export requires new filename")
    counts={"attractions":0,"shapes":0,"skipped":0}
    try:
        with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro",uri=True)) as db,out.open("x",encoding="utf-8") as f:
            f.write(json.dumps({"format":"kurdway-osm-expansion-v1","attribution":"OpenStreetMap contributors (ODbL)"})+"\n")
            for table,sql in (("attractions","SELECT region,osm_id,latitude,longitude,category,tags FROM geographic_attractions"),("shapes","SELECT region,osm_type,osm_id,category,geometry,tags FROM geographic_shapes")):
                for row in db.execute(sql):
                    try:
                        if table=="attractions":
                            r,i,lat,lon,k,t=row;v=clean(r,"node",i,k,{"type":"Point","coordinates":[lon,lat]},t)
                        else:v=clean(*row)
                    except (ValueError,TypeError,KeyError):counts["skipped"]+=1;continue
                    f.write(json.dumps([table,*v],ensure_ascii=False,separators=(",",":"))+"\n")
                    counts[table]+=1
                    if counts["attractions"]+counts["shapes"]>LIMIT:raise ValueError("Too many rows")
    except BaseException:
        out.unlink(missing_ok=True);raise
    print("EXPANSION EXPORT PASS",counts,out)
def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS public_geo_expansion(
      group_name TEXT NOT NULL,region TEXT NOT NULL,osm_type TEXT NOT NULL,osm_id INTEGER NOT NULL,
      category TEXT NOT NULL,geometry TEXT NOT NULL,tags TEXT NOT NULL,
      west REAL NOT NULL,south REAL NOT NULL,east REAL NOT NULL,north REAL NOT NULL,
      PRIMARY KEY(group_name,region,osm_type,osm_id))""")
    db.execute("CREATE INDEX IF NOT EXISTS expansion_filter ON public_geo_expansion(region,category,group_name)")
def ingest(db,path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size>512*1024*1024:raise ValueError("Missing or oversized transfer")
    total=0
    with db:
        db.execute("BEGIN IMMEDIATE");schema(db)
        with path.open(encoding="utf-8") as f:
            if json.loads(f.readline()).get("format")!="kurdway-osm-expansion-v1":raise ValueError("Wrong format")
            for line in f:
                if len(line)>4000000:raise ValueError("Oversized row")
                group,*row=json.loads(line)
                if group not in ("attractions","shapes"):raise ValueError("Invalid group")
                r,typ,i,k,g,t=clean(*row)
                if group=="attractions" and (typ!="node" or g["type"]!="Point"):raise ValueError("Invalid attraction")
                pts=list(vertices(g));xs,ys=zip(*pts)
                db.execute("INSERT OR IGNORE INTO public_geo_expansion VALUES(?,?,?,?,?,?,?,?,?,?,?)",(group,r,typ,i,k,json.dumps(g,separators=(",",":")),json.dumps(t,ensure_ascii=False),min(xs),min(ys),max(xs),max(ys)))
                total+=1
                if total>LIMIT:raise ValueError("Too many rows")
        if not total:raise ValueError("Empty import")
        if db.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:raise ValueError("Integrity check failed")
    return total
API=r'''
import json
from contextlib import closing
from fastapi import APIRouter,Request,Query,HTTPException
from database import connect
from KURDWAY_GEODATA_EXPANSION_BUILD import schema,REGIONS,CATEGORIES
router=APIRouter()
def init_expansion():
    with closing(connect()) as db,db:schema(db)
def local(request):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):raise HTTPException(403)
@router.get("/api/geography/expansion/coverage")
def coverage(request:Request):
    local(request)
    with closing(connect()) as db:
        rows=db.execute("SELECT region,group_name,count(*) FROM public_geo_expansion GROUP BY region,group_name").fetchall()
    return {"counts":[{"region":r,"group":g,"count":n} for r,g,n in rows],"verification":"unverified"}
@router.get("/api/geography/expansion")
def features(request:Request,west:float=Query(ge=-180,le=180),south:float=Query(ge=-90,le=90),east:float=Query(ge=-180,le=180),north:float=Query(ge=-90,le=90),region:str="all",category:str="all",group:str="attractions",limit:int=Query(100,ge=1,le=300)):
    local(request)
    if not 0<east-west<=2 or not 0<north-south<=2 or region not in {"all",*REGIONS} or category not in {"all",*CATEGORIES} or group not in ("attractions","shapes"):raise HTTPException(422,"Choose a valid map area up to two degrees")
    with closing(connect()) as db:
        rows=db.execute("""SELECT region,osm_type,osm_id,category,geometry,tags FROM public_geo_expansion WHERE group_name=? AND (?='all' OR region=?) AND (?='all' OR category=?) AND east>=? AND west<=? AND north>=? AND south<=? ORDER BY region,osm_type,osm_id LIMIT ?""",(group,region,region,category,category,west,east,south,north,limit+1))
        out=[];size=0;truncated=False
        for r,t,i,k,g,raw in rows:
            if len(out)>=limit or size+len(g)+len(raw)>2000000:truncated=True;break
            size+=len(g)+len(raw);tags=json.loads(raw)
            out.append({"type":"Feature","id":f"{r}:{t}:{i}","geometry":json.loads(g),"properties":{"name":tags.get("name:en") or tags.get("name") or k,"category":k,"region":r,"verification":"unverified","navigation_verified":False,"source":"OpenStreetMap","source_url":f"https://www.openstreetmap.org/{t}/{i}"}})
    return {"type":"FeatureCollection","features":out,"truncated":truncated,"attribution":"© OpenStreetMap contributors (ODbL)"}
'''
TEST=r'''
import sqlite3,json
from KURDWAY_GEODATA_EXPANSION_BUILD import ingest,clean
def test_expansion_import(tmp_path):
    p=tmp_path/"test.jsonl"
    row=["attractions","iq","node",123,"spring",{"type":"Point","coordinates":[44,36]},{"name":"Test","email":"private@example.com"}]
    p.write_text(json.dumps({"format":"kurdway-osm-expansion-v1"})+"\n"+json.dumps(row)+"\n")
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE users(email)")
    assert ingest(db,p)==1
    assert ingest(db,p)==1
    assert db.execute("SELECT count(*) FROM public_geo_expansion").fetchone()[0]==1
    assert "private@example.com" not in db.execute("SELECT tags FROM public_geo_expansion").fetchone()[0]
def test_restricted_and_invalid():
    import pytest
    with pytest.raises(ValueError):clean("iq","node",1,"spring",{"type":"Point","coordinates":[44,36]},{"access":"private"})
    with pytest.raises(ValueError):clean("iq","node",1,"spring",{"type":"Point","coordinates":[444,36]}, {})
'''
def build():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    files=("server.py","platform_preview.py","geo_expansion.py","test_geo_expansion.py")
    old={n:(ROOT/n).read_text() if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source")
    if old["geo_expansion.py"] is not None:
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("EXPANSION ALREADY INSTALLED");return
    if old["test_geo_expansion.py"] is not None:raise SystemExit("Existing test")
    s=old["server.py"];a="from database import initialize";b="    init_community()\n";c="app.include_router(community_router)"
    if any(s.count(x)!=1 for x in (a,b,c)):raise SystemExit("Unexpected server")
    new={**old,"server.py":s.replace(a,a+"\nfrom geo_expansion import router as expansion_router, init_expansion").replace(b,b+"    init_expansion()\n").replace(c,c+"\napp.include_router(expansion_router)"),"platform_preview.py":old["platform_preview.py"].replace("PUBLIC=frozenset({",'PUBLIC=frozenset({"/api/geography/expansion","/api/geography/expansion/coverage",',1),"geo_expansion.py":API,"test_geo_expansion.py":TEST}
    backup=Path.home()/"kurdway-backups"/("EXPANSION-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"));backup.mkdir(parents=True,mode=0o700)
    for n,v in old.items():
        if v is not None:shutil.copy2(ROOT/n,backup/n)
    try:
        for n,v in new.items():(ROOT/n).write_text(v.rstrip()+"\n",encoding="utf-8")
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for n,v in old.items():
            if v is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(v)
        raise
    print("EXPANSION BUILD PASS — import data and restart preview")
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    e=sub.add_parser("export");e.add_argument("output",type=Path);e.add_argument("--source",type=Path,default=Path.home()/".kurdway/development.sqlite3")
    i=sub.add_parser("import");i.add_argument("input",type=Path)
    sub.add_parser("build")
    a=p.parse_args()
    if a.action=="export":export(a.source,a.output)
    elif a.action=="build":build()
    else:
        from database import connect
        with closing(connect()) as db:
            n=ingest(db,a.input)
            print("EXPANSION IMPORT PASS",n,"validated rows; existing records preserved")
            print(db.execute("SELECT region,group_name,count(*) FROM public_geo_expansion GROUP BY region,group_name").fetchall())
if __name__=="__main__":main()
