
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
