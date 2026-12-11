
import json,unicodedata,re,sqlite3
from atlas_result_quality import unique_ranked
from atlas_names import display_name, kurdish_query, category_rank
from atlas_name_quality import search_name_metadata, category_name_priority
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))

def atlas_rank_key(item):
    rank, label, identity, feature = item
    category = feature.get("properties", {}).get("category", "")

    priority = {
        "city": 0,
        "mountain": 0,
        "peak": 0,
        "town": 1,
        "village": 2,
        "mountain_range": 2,
        "hamlet": 3
    }.get(category, 5)

    return rank, category_name_priority(rank,category,label), priority, label, identity

def expanded_ranked(db,q,region,category,language,limit,*,fuzzy=False):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='public_geo_expansion'").fetchone():return []
    from atlas_search_intelligence import fuzzy_rank, MAX_FUZZY_ROWS
    needle=kurdish_query(norm(q.strip()))
    def records():
        sql="""SELECT region,osm_type,osm_id,category,tags,geometry,group_name FROM public_geo_expansion WHERE (?='all' OR region=?) AND (?='all' OR category=?)"""
        params=(region,region,category,category)
        if fuzzy:
            sql+=" ORDER BY osm_id,region,osm_type,category,group_name LIMIT ?"
            params+=(MAX_FUZZY_ROWS,)
        for r,t,i,k,raw,geo,group in db.execute(sql,params):
            tags=json.loads(raw)
            names=[v for key,v in tags.items() if (key=="name" or key.startswith("name:") or key=="alt_name") and isinstance(v,str) and v.strip()]
            vals=[kurdish_query(norm(v)) for v in names]
            rank=0 if needle in vals else 1 if any(v.startswith(needle) for v in vals) else 2 if any(needle in v for v in vals) else 3
            if rank==3 and needle not in (k,norm(k.replace("_"," "))):
                if not fuzzy:
                    continue
                approximate=fuzzy_rank(needle,names)
                if approximate is None:
                    continue
                rank=approximate
            metadata=search_name_metadata(tags,language,names[0] if names else k.replace("_"," "))
            label=metadata['name']
            rank=category_rank(needle,k,rank)
            g=json.loads(geo);p=g["coordinates"]
            while isinstance(p[0],list):p=p[0]
            props={"name":label,"region":r,"category":k,"osm_type":t,"osm_id":str(i),"source":"OpenStreetMap","source_url":f"https://www.openstreetmap.org/{t}/{i}","verification":"unverified","navigation_verified":False,"position_type":"mapped_point" if group=="attractions" else "geometry_reference"}
            props.update(metadata)
            yield (rank,label.casefold(),str(i),{"type":"Feature","id":f"{r}:{t}:{i}:{group}","geometry":{"type":"Point","coordinates":p},"properties":props})
    return unique_ranked(records(), atlas_rank_key, limit)
