"""Bounded OSM settlement catalogue; local development only."""
import json
import math
import unicodedata
from contextlib import closing
from database import connect, initialize
from geography import BOXES
from urllib.request import Request as URLRequest, urlopen
from urllib.parse import urlencode
import ssl
import certifi
from fastapi import APIRouter, Request, HTTPException, Query

router = APIRouter()
KINDS = {"city", "town", "village", "hamlet"}
REGIONS = {"iq", "ir", "tr", "sy"}
NAME_KEYS = ("name", "name:en", "name:ckb", "name:ku", "name:kmr", "alt_name", "name:ar", "name:fa", "name:tr")
LIMIT = 5000

def normalize(data, region):
    if region not in REGIONS or not isinstance(data, dict) or data.get("remark"):
        raise ValueError("Invalid or incomplete source response")
    elements = data.get("elements")
    if not isinstance(elements, list) or len(elements) >= LIMIT:
        raise ValueError("Invalid or potentially truncated source response")
    rows = {}
    for item in elements:
        if not isinstance(item, dict) or item.get("type") != "node":
            continue
        ident, lat, lon, tags = (item.get(k) for k in ("id","lat","lon","tags"))
        if type(ident) is not int or not 0 < ident < 2**63:
            continue
        if not all(type(x) in (float,int) and math.isfinite(x) for x in (lat,lon)):
            continue
        south, west, north, east = BOXES[region]
        if not south <= lat <= north or not west <= lon <= east:
            continue
        if not isinstance(tags,dict) or not isinstance(tags.get("place"),str) or tags["place"] not in KINDS:
            continue
        names = {k: unicodedata.normalize("NFC",tags[k].strip())[:300] for k in NAME_KEYS
                 if isinstance(tags.get(k),str) and tags[k].strip()}
        if not names:
            continue
        rows[ident] = (region,ident,lat,lon,tags["place"],json.dumps(names,ensure_ascii=False))
    return list(rows.values())

def initialize_places():
    with closing(connect()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS geographic_places (
            region TEXT NOT NULL, osm_id INTEGER NOT NULL, latitude REAL NOT NULL,
            longitude REAL NOT NULL, kind TEXT NOT NULL, names TEXT NOT NULL,
            fetched_at TEXT NOT NULL, PRIMARY KEY(region,osm_id))""")

def store(data,region):
    rows=normalize(data,region)
    if not rows:
        raise ValueError("No valid places; existing data preserved")
    initialize_places()
    with closing(connect()) as db, db:
        db.executemany("""INSERT INTO geographic_places VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(region,osm_id) DO UPDATE SET latitude=excluded.latitude,longitude=excluded.longitude,
        kind=excluded.kind,names=excluded.names,fetched_at=excluded.fetched_at""",rows)
    return len(rows)

@router.get("/api/geography/places")
def places(request:Request, region:str, limit:int=Query(500,ge=1,le=1000), after:int=Query(0,ge=0,le=2**63-1)):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):
        raise HTTPException(403)
    if region not in REGIONS:
        raise HTTPException(400,"Unknown region")
    initialize_places()
    with closing(connect()) as db:
        rows=db.execute("""SELECT osm_id,latitude,longitude,kind,names,fetched_at
        FROM geographic_places WHERE region=? AND osm_id>? ORDER BY osm_id LIMIT ?""",
        (region,after,limit+1)).fetchall()
    more=len(rows)>limit
    features=[{"type":"Feature","id":f"osm:node:{i}","geometry":{"type":"Point","coordinates":[lon,lat]},
       "properties":{**json.loads(names),"region":region,"kind":kind,"source":"OpenStreetMap",
       "source_url":f"https://www.openstreetmap.org/node/{i}","verification":"unverified","fetched_at":ts}}
       for i,lat,lon,kind,names,ts in rows[:limit]]
    return {"type":"FeatureCollection","features":features,"next_after":rows[limit-1][0] if more else None,
            "attribution":"© OpenStreetMap contributors (ODbL)",
            "coverage":"Incomplete source observations; regional labels require geographic review."}




def viewport_rows(db, west, south, east, north,
                  region="all", limit=500):

    if not all(math.isfinite(v) for v in
               (west, south, east, north)):
        raise ValueError("Invalid bounds")

    if not (
        -180 <= west < east <= 180
        and -90 <= south < north <= 90
        and east-west <= 2
        and north-south <= 2
    ):
        raise ValueError("Zoom closer")

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if not 1 <= limit <= 1000:
        raise ValueError("Invalid limit")

    rows = db.execute("""
        SELECT region, osm_id, latitude, longitude,
               kind, names, fetched_at
        FROM geographic_places
        WHERE longitude BETWEEN ? AND ?
          AND latitude BETWEEN ? AND ?
          AND (? = 'all' OR region = ?)
        ORDER BY
            CASE kind
                WHEN 'city' THEN 0
                WHEN 'town' THEN 1
                WHEN 'village' THEN 2
                ELSE 3
            END,
            osm_id, region
        LIMIT ?
    """, (west, east, south, north,
          region, region, limit+1)).fetchall()

    features = []

    for r, i, lat, lon, kind, raw, ts in rows[:limit]:

        names = json.loads(raw)

        features.append({
            "type": "Feature",
            "id": f"osm:node:{i}",
            "geometry": {
                "type": "Point",
                "coordinates": [lon, lat]
            },
            "properties": {
                **names,
                "region": r,
                "kind": kind,
                "source": "OpenStreetMap",
                "source_url":
                    f"https://www.openstreetmap.org/node/{i}",
                "verification": "unverified",
                "navigation_verified": False,
                "position_type": "mapped_point",
                "fetched_at": ts
            }
        })

    return {
        "type": "FeatureCollection",
        "features": features,
        "truncated": len(rows) > limit,
        "attribution":
            "OpenStreetMap contributors (ODbL)",
        "coverage_complete": False,
        "navigation_verified": False
    }


@router.get("/api/geography/places/viewport")
def places_viewport(
    request: Request,
    west: float,
    south: float,
    east: float,
    north: float,
    region: str = "all",
    limit: int = Query(500, ge=1, le=1000)
):
    if not request.client or request.client.host not in (
        "127.0.0.1", "::1"
    ):
        raise HTTPException(403)

    try:
        with closing(connect()) as db:
            return viewport_rows(
                db, west, south, east, north,
                region, limit
            )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def import_file(path, region):
    """Import an explicitly supplied OSM Overpass JSON extract; no network or private data."""
    with open(path, "rb") as source:
        raw = source.read(16 * 1024 * 1024 + 1)
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("Extract exceeds 16 MiB; split it into smaller areas")
    data = json.loads(raw)
    if not normalize(data, region):
        raise ValueError("No valid places in approximate region; existing data preserved")
    initialize()
    return store(data, region)

def download_area(region, bounds):
    """Fetch a bounded public OSM settlement extract; never transmit user GPS."""
    south,west,north,east=bounds
    bs,bw,bn,be=BOXES[region]
    if not (bs<=south<north<=bn and bw<=west<east<=be and north-south<=0.5 and east-west<=0.5):
        raise ValueError("Select an area of at most 0.5 by 0.5 degrees inside the region")
    box=",".join(map(str,bounds))
    query='[out:json][timeout:25];node["place"~"^(city|town|village|hamlet)$"]('+box+');out 5000;'
    req=URLRequest("https://overpass-api.de/api/interpreter",data=urlencode({"data":query}).encode(),headers={"User-Agent":"KURDWAY-Geographic-Importer/0.1"})
    with urlopen(req,timeout=45,context=ssl.create_default_context(cafile=certifi.where())) as response:
        raw=response.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:
        raise ValueError("Extract exceeds size limit")
    data=json.loads(raw)
    if not normalize(data,region):
        raise ValueError("No valid settlements; existing records preserved")
    initialize()
    return store(data,region)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Import OSM settlement observations")
    parser.add_argument("region", choices=sorted(REGIONS))
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file")
    group.add_argument("--bounds", nargs=4,type=float,metavar=("SOUTH","WEST","NORTH","EAST"))
    args=parser.parse_args()
    try:
        count=import_file(args.file,args.region) if args.file else download_area(args.region,args.bounds)
        print(f"{count} settlement observations saved (unverified)")
    except (OSError,ValueError) as exc:
        parser.exit(1,f"Import failed: {exc}\n")
