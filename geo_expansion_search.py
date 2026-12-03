
import json,unicodedata,re,sqlite3
from heapq import nsmallest
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
def expanded_ranked(db,q,region,category,language,limit):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='public_geo_expansion'").fetchone():return []
    needle=norm(q.strip())
    def records():
        sql="""SELECT region,osm_type,osm_id,category,tags,geometry,group_name FROM public_geo_expansion WHERE (?='all' OR region=?) AND (?='all' OR category=?)"""
        for r,t,i,k,raw,geo,group in db.execute(sql,(region,region,category,category)):
            tags=json.loads(raw)
            names=[v for key,v in tags.items() if (key=="name" or key.startswith("name:") or key=="alt_name") and isinstance(v,str) and v.strip()]
            vals=[norm(v) for v in names]
            rank=0 if needle in vals else 1 if any(v.startswith(needle) for v in vals) else 2 if any(needle in v for v in vals) else 3
            if rank==3 and needle not in (k,norm(k.replace("_"," "))):continue
            label=tags.get("name:"+language) or tags.get("name") or (names[0] if names else k.replace("_"," "))
            g=json.loads(geo);p=g["coordinates"]
            while isinstance(p[0],list):p=p[0]
            props={"name":label,"region":r,"category":k,"osm_type":t,"osm_id":str(i),"source":"OpenStreetMap","source_url":f"https://www.openstreetmap.org/{t}/{i}","verification":"unverified","navigation_verified":False,"position_type":"mapped_point" if group=="attractions" else "geometry_reference"}
            yield (rank,label.casefold(),str(i),{"type":"Feature","id":f"{r}:{t}:{i}:{group}","geometry":{"type":"Point","coordinates":p},"properties":props})
    return nsmallest(limit,records(),key=lambda x:x[:3])
