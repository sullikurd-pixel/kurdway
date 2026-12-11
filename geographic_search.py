
"""Search existing public OSM mountain and settlement observations."""
import json,unicodedata,math
from atlas_names import display_name, kurdish_query, category_rank
from atlas_name_quality import search_name_metadata
from contextlib import closing
from fastapi import APIRouter,Request,Query,HTTPException
from database import connect
from geography import BOXES
from geo_expansion_search import expanded_ranked, atlas_rank_key
from atlas_result_quality import unique_ranked
from KURDWAY_GEODATA_EXPANSION_BUILD import CATEGORIES as EXTRA_CATEGORIES
router=APIRouter()
CATEGORIES={"all","mountain","city","town","village","hamlet"} | EXTRA_CATEGORIES
def normalized(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
def search_rows(db,q,region,category,language,limit,*,fuzzy=False):
    needle=kurdish_query(normalized(q.strip()))
    from atlas_search_intelligence import fuzzy_rank, MAX_FUZZY_ROWS
    matches=[]
    for table,kindcol,tagscol in (("geographic_peaks","'mountain'","tags"),("geographic_places","kind","names")):
        sql=f"SELECT region,osm_id,latitude,longitude,{kindcol},{tagscol} FROM {table} WHERE (?='all' OR region=?)"
        params=(region,region)
        if fuzzy:
            sql+=f" AND (?='all' OR {kindcol}=?) ORDER BY osm_id,region LIMIT ?"
            params+=(category,category,MAX_FUZZY_ROWS)
        for r,i,lat,lon,kind,raw in db.execute(sql,params):
            if category!="all" and category!=kind:continue
            if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (lat,lon)) or abs(lat)>90 or abs(lon)>180:continue
            try: tags=json.loads(raw)
            except (TypeError,ValueError):continue
            if not isinstance(tags,dict):continue
            names=[v for k,v in tags.items() if (k=="name" or k.startswith("name:") or k=="alt_name") and isinstance(v,str) and v.strip()]
            if not names:continue
            values=[kurdish_query(normalized(v)) for v in names]
            rank=0 if needle in values else 1 if any(v.startswith(needle) for v in values) else 2 if any(needle in v for v in values) else 3
            if rank==3 and len(needle)>=5 and needle.isascii() and needle.isalpha():
                import re
                folded=re.sub(r"([a-z])\1+",r"\1",needle)
                if any(folded==re.sub(r"([a-z])\1+",r"\1",word) for v in values for word in v.split()):
                    rank=1.5
            if rank==3 and needle!=kind:
                if not fuzzy:
                    continue
                approximate=fuzzy_rank(needle,names)
                if approximate is None:
                    continue
                rank=approximate
            metadata=search_name_metadata(tags,language,names[0])
            name=metadata['name']
            rank=category_rank(needle,kind,rank)
            if not isinstance(name,str):name=names[0]
            p={"name":name,"region":r,"category":kind,"osm_type":"node","osm_id":str(i),"verification":"unverified","navigation_verified":False,"position_type":"mapped_point","source":"OpenStreetMap","source_url":f"https://www.openstreetmap.org/node/{i}"}
            p.update(metadata)
            if isinstance(tags.get("ele"),str):p["ele"]=tags["ele"]
            matches.append((rank,name.casefold(),str(i),{"type":"Feature","id":f"{r}:{kind}:{i}","geometry":{"type":"Point","coordinates":[lon,lat]},"properties":p}))
    matches.extend(expanded_ranked(
        db,q,region,category,language,limit,fuzzy=fuzzy
    ))
    return [
        x[3] for x in unique_ranked(
            matches, atlas_rank_key, limit
        )
    ]
@router.get("/api/geography/search")
def search(request:Request,q:str=Query(min_length=2,max_length=100),region:str="all",category:str="all",language:str="en",limit:int=Query(30,ge=1,le=60)):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):raise HTTPException(403)
    if region not in {"all",*BOXES} or language not in {"en","ckb","ku","kmr","fa","ar","tr"}:raise HTTPException(422,"Invalid filter")
    if category not in CATEGORIES:
        return {"type":"FeatureCollection","features":[],"coverage":"Category not imported in this preview"}
    if len(q.strip())<2:raise HTTPException(422,"Enter a search term")
    from atlas_search_intelligence import smart_search
    with closing(connect()) as db:rows=smart_search(db,q,region,category,language,limit)
    return {"type":"FeatureCollection","features":rows,"attribution":"© OpenStreetMap contributors (ODbL)","coverage":"Imported peaks, settlements, interest points and geometry references; not verified trailheads"}
@router.get("/api/geography/coverage")
def coverage(request:Request):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):raise HTTPException(403)
    with closing(connect()) as db:
        counts={r:{"mountains":0,"settlements":0} for r in BOXES}
        for t,k in (("geographic_peaks","mountains"),("geographic_places","settlements")):
            for r,n in db.execute(f"SELECT region,count(*) FROM {t} GROUP BY region"):
                if r in counts:counts[r][k]=n
    return {"regions":counts,"offline_basemap":False,"verified_routes":False}


@router.get("/api/geography/atlas-coverage")
def atlas_coverage(request: Request):
    if not request.client or request.client.host not in (
        "127.0.0.1", "::1"
    ):
        raise HTTPException(403)

    from atlas_coverage import coverage_summary

    with closing(connect()) as db:
        return coverage_summary(db)
