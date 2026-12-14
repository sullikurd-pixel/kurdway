"""Local geographic catalogue. OSM observations, not field-verified routes."""
import argparse
import json
import math
import time
import ssl
import certifi
from contextlib import closing
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
from database import connect, initialize
from fastapi import APIRouter, Request as APIRequest, HTTPException

BOXES = {"iq": (34.5,42,37.5,46.5), "ir": (33,44.5,38.5,48.5),
         "tr": (36.5,38,40.5,45), "sy": (35.5,36,37.5,42.5)}
LIMIT = 2500
router = APIRouter()

# OpenStreetMap contributors (ODbL), node 2486439408, version 20.
# https://www.openstreetmap.org/node/2486439408
HALGURD = ("iq", 2486439408, 36.7411141, 44.8613873, {
    "name": "لووتکەی چیای هەڵگورد",
    "name:en": "Hallgurd mountain",
    "name:ckb": "لووتکەی چیای هەڵگورد",
    "name:ku": "Lûtkey Çiyay Hellgurd",
    "alt_name": "Halgurd",
    "ele": "3607",
}, "2024-02-17T18:59:14Z")

def init_geography():
    with closing(connect()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS geographic_peaks (
            region TEXT NOT NULL, osm_id INTEGER NOT NULL,
            latitude REAL NOT NULL, longitude REAL NOT NULL,
            tags TEXT NOT NULL, fetched_at TEXT NOT NULL,
            PRIMARY KEY(region, osm_id))""")
        region, osm_id, latitude, longitude, tags, source_timestamp = HALGURD
        db.execute(
            """INSERT INTO geographic_peaks VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(region, osm_id) DO NOTHING""",
            (region, osm_id, latitude, longitude,
             json.dumps(tags, ensure_ascii=False), source_timestamp),
        )

def normalize(data, region):
    if region not in BOXES or data.get("remark"):
        raise ValueError("Invalid region or incomplete source response")
    items = data.get("elements")
    if not isinstance(items, list) or len(items) > LIMIT:
        raise ValueError("Invalid source response")
    south, west, north, east = BOXES[region]
    rows = {}
    for e in items:
        if not isinstance(e, dict) or e.get("type") != "node":
            continue
        i, lat, lon, tags = (e.get(k) for k in ("id","lat","lon","tags"))
        if type(i) is not int or not 0 < i < 2**63:
            continue
        if not all(type(v) in (int,float) and math.isfinite(v) for v in (lat,lon)):
            continue
        if not south <= lat <= north or not west <= lon <= east:
            continue
        if not isinstance(tags, dict) or tags.get("natural") != "peak":
            continue
        clean = {k: tags[k].strip()[:300] for k in
                 ("name","name:en","name:ckb","name:ku","alt_name","ele","wikimedia_commons","description")
                 if isinstance(tags.get(k),str) and tags[k].strip()}
        if not any(clean.get(k) for k in ("name","name:en","name:ckb","name:ku")):
            continue
        rows[i] = (region,i,lat,lon,json.dumps(clean,ensure_ascii=False))
    return list(rows.values())

def store(region, data):
    rows = normalize(data, region)
    if not rows:
        raise ValueError("No valid peaks returned; existing records preserved")
    with closing(connect()) as db, db:
        db.executemany("""INSERT INTO geographic_peaks VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)
            ON CONFLICT(region,osm_id) DO UPDATE SET latitude=excluded.latitude,
            longitude=excluded.longitude,tags=excluded.tags,fetched_at=excluded.fetched_at""", rows)
    return len(rows)

def download_once(region, bounds=None):
    box = ",".join(map(str,bounds or BOXES[region]))
    query = '[out:json][timeout:25];node["natural"="peak"]["name"]('+box+');out 2500;'
    req = Request("https://overpass-api.de/api/interpreter",
                  data=urlencode({"data":query}).encode(),
                  headers={"User-Agent":"KURDWAY-Geographic-Preview/0.1"})
    with urlopen(req, timeout=45, context=ssl.create_default_context(cafile=certifi.where())) as response:
        raw = response.read(12*1024*1024+1)
    if len(raw) > 12*1024*1024:
        raise ValueError("Response exceeds size limit")
    return json.loads(raw)

def download(region, bounds=None):
    """Retry temporary gateway failures, without bypassing TLS or rate limits."""
    for attempt in range(3):
        try:
            return download_once(region) if bounds is None else download_once(region, bounds)
        except HTTPError as exc:
            if exc.code not in (502, 503, 504) or attempt == 2:
                raise
            delay = 30 * (attempt + 1)
            print(f"{region}: HTTP {exc.code}; retry {attempt+2}/3 in {delay}s", flush=True)
            exc.close()
            time.sleep(delay)
        except TimeoutError:
            if attempt == 2:
                raise
            delay = 30 * (attempt + 1)
            print(f"{region}: read timeout; retry {attempt+2}/3 in {delay}s", flush=True)
            time.sleep(delay)

def subregions(region):
    south,west,north,east = BOXES[region]
    midlat,midlon = (south+north)/2,(west+east)/2
    return [(s,w,n,e) for s,n in ((south,midlat),(midlat,north))
            for w,e in ((west,midlon),(midlon,east))]

def import_tiles(region):
    failed = False
    for i,bounds in enumerate(subregions(region),1):
        if i > 1:
            time.sleep(15)
        print(f"{region}: tile {i}/4",flush=True)
        try:
            data = download(region,bounds)
            rows = normalize(data,region)
            if len(data["elements"]) >= LIMIT:
                raise ValueError("Tile hit query limit; further subdivision required")
            if rows:
                print(f"{region}: tile {i}: {store(region,data)} records saved",flush=True)
            else:
                print(f"{region}: tile {i}: no valid named peaks",flush=True)
        except HTTPError as exc:
            failed = True
            print(f"{region}: tile {i} failed: {exc}",flush=True)
            if exc.code == 429:
                raise
        except Exception as exc:
            failed = True
            print(f"{region}: tile {i} failed; existing records preserved: {exc}",flush=True)
    return not failed

@router.get("/api/geography/peaks")
def peaks(request: APIRequest):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):
        raise HTTPException(403)
    with closing(connect()) as db:
        rows = db.execute("SELECT region,osm_id,latitude,longitude,tags,fetched_at FROM geographic_peaks ORDER BY region,osm_id LIMIT 10000").fetchall()
    features = [{"type":"Feature","id":f"{r}:{i}",
        "geometry":{"type":"Point","coordinates":[lon,lat]},
        "properties":{**json.loads(tags),"region":r,"osm_id":str(i),
        "source":"OpenStreetMap","verification":"unverified","fetched_at":ts,
        "source_url":f"https://www.openstreetmap.org/node/{i}"}}
        for r,i,lat,lon,tags,ts in rows]
    return {"type":"FeatureCollection","features":features,
            "attribution":"© OpenStreetMap contributors (ODbL)",
            "coverage":"Approximate search boxes, not political boundaries; incomplete and unverified."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("region",choices=[*BOXES,"all"])
    parser.add_argument("--tiles",action="store_true",help="Import four smaller search boxes per region")
    args=parser.parse_args()
    initialize()
    init_geography()
    failed=False
    regions=list(BOXES) if args.region=="all" else [args.region]
    for idx,region in enumerate(regions):
        if idx:
            time.sleep(10)
        try:
            if args.tiles:
                failed = not import_tiles(region) or failed
            else:
                print(f"{region}: {store(region,download(region))} peaks saved",flush=True)
        except Exception as exc:
            failed=True
            print(f"{region}: import failed; existing data preserved: {exc}",flush=True)
            if isinstance(exc, HTTPError) and exc.code == 429:
                break
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
