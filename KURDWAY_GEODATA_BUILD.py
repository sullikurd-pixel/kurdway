#!/usr/bin/env python3
"""KURDWAY public OSM catalogue transfer. Standard library only for Mac export."""
import argparse,json,math,sqlite3,sys,os
from pathlib import Path
from contextlib import closing
BOXES={"iq":(34.5,42,37.5,46.5),"ir":(33,44.5,38.5,48.5),"tr":(36.5,38,40.5,45),"sy":(35.5,36,37.5,42.5)}
KEYS={"name","name:en","name:ckb","name:ku","name:kmr","name:fa","name:ar","name:tr","alt_name","ele"}
KINDS={"city","town","village","hamlet"}
MAX=250000
TABLES=(("geographic_peaks","tags",False),("geographic_places","names",True))
def clean(region,i,lat,lon,raw,kind=None):
    if region not in BOXES or type(i)!=int or not 0<i<2**63:raise ValueError("Invalid source identity")
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (lat,lon)):raise ValueError("Invalid coordinates")
    s,w,n,e=BOXES[region]
    if not(s<=lat<=n and w<=lon<=e):raise ValueError("Point outside configured search box")
    if kind is not None and kind not in KINDS:raise ValueError("Unsupported settlement kind")
    tags=json.loads(raw) if isinstance(raw,str) else raw
    if not isinstance(tags,dict):raise ValueError("Invalid tags")
    tags={k:v.strip()[:300] for k,v in tags.items() if k in KEYS and isinstance(v,str) and v.strip()}
    if not any(k=="name" or k.startswith("name:") for k in tags):raise ValueError("Missing name")
    return [region,i,lat,lon,kind,tags]
def export(source,target):
    if not source.is_file() or source.is_symlink():raise ValueError("Missing or unsafe source")
    if target.exists() or target.is_symlink():raise ValueError("Choose a new export filename")
    data={"format":"kurdway-osm-transfer-v1","attribution":"© OpenStreetMap contributors (ODbL)","mountains":[],"settlements":[]}
    skipped=0
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for table,col,places in TABLES:
            rows=db.execute(f"SELECT region,osm_id,latitude,longitude,{col}"+(",kind" if places else "")+f" FROM {table}")
            dest=data["settlements" if places else "mountains"]
            for row in rows:
                try:dest.append(clean(*row))
                except (ValueError,TypeError):skipped+=1
                if len(dest)>MAX:raise ValueError("Export limit exceeded")
    if not data["mountains"] and not data["settlements"]:raise ValueError("No valid geographic observations")
    with target.open("x",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,separators=(",",":"))
    print("EXPORTED:",target,"mountains:",len(data["mountains"]),"settlements:",len(data["settlements"]),"skipped:",skipped)
def read_transfer(path):
    if path.stat().st_size>128*1024*1024:raise ValueError("Transfer exceeds 128 MiB")
    data=json.loads(path.read_text(encoding="utf-8"))
    if set(data)!={"format","attribution","mountains","settlements"} or data["format"]!="kurdway-osm-transfer-v1":raise ValueError("Invalid transfer format")
    result=[]
    for key in ("mountains","settlements"):
        rows=data[key]
        if not isinstance(rows,list) or len(rows)>MAX:raise ValueError("Invalid row count")
        out=[];seen=set()
        for row in rows:
            if not isinstance(row,list) or len(row)!=6:raise ValueError("Invalid row")
            r,i,lat,lon,kind,tags=row
            if (key=="mountains" and kind is not None) or (key=="settlements" and kind not in KINDS):raise ValueError("Invalid category")
            v=clean(r,i,lat,lon,tags,kind)
            if (r,i) in seen:raise ValueError("Duplicate observation")
            seen.add((r,i));out.append(v)
        result.append(out)
    if not any(result):raise ValueError("Empty import refused")
    return result
def load(path):
    from database import initialize,connect
    from geography import init_geography
    from places_catalogue import initialize_places
    peaks,places=read_transfer(path)
    initialize();init_geography();initialize_places()
    with closing(connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.executemany("""INSERT INTO geographic_peaks(region,osm_id,latitude,longitude,tags,fetched_at) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(region,osm_id) DO NOTHING""",[(r,i,lat,lon,json.dumps(tags,ensure_ascii=False)) for r,i,lat,lon,k,tags in peaks])
        db.executemany("""INSERT INTO geographic_places(region,osm_id,latitude,longitude,kind,names,fetched_at) VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(region,osm_id) DO NOTHING""",[(r,i,lat,lon,k,json.dumps(tags,ensure_ascii=False)) for r,i,lat,lon,k,tags in places])
        if db.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:raise RuntimeError("Integrity check failed")
    print("GEODATA IMPORT PASS — existing records preserved; observations unverified")
    report()
def report():
    from database import connect
    with closing(connect()) as db:
        for table,_,_ in TABLES:
            print(table,db.execute(f"SELECT region,count(*) FROM {table} GROUP BY region ORDER BY region").fetchall())
def selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        src=Path(d)/"source.sqlite3";out=Path(d)/"public.json"
        with closing(sqlite3.connect(src)) as db,db:
            db.execute("CREATE TABLE geographic_peaks(region,osm_id,latitude,longitude,tags)")
            db.execute("CREATE TABLE geographic_places(region,osm_id,latitude,longitude,names,kind)")
            db.execute("CREATE TABLE users(email)")
            db.execute("INSERT INTO users VALUES('private@example.com')")
            db.execute("INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",("iq",1,36,44,json.dumps({"name":"Synthetic test","private":"secret"})))
            db.execute("INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",("iq",2,36,44,json.dumps({"name":"Synthetic town"}),"town"))
        export(src,out)
        p,s=read_transfer(out)
        assert len(p)==len(s)==1 and "private@example.com" not in out.read_text() and "secret" not in out.read_text()
        assert p[0][4] is None and s[0][4]=="town"
        try:clean("iq",3,0,0,{"name":"bad"})
        except ValueError:pass
        else:raise AssertionError("Invalid coordinates accepted")
    print("GEODATA SELFTEST PASS")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    e=sub.add_parser("export");e.add_argument("output",type=Path);e.add_argument("--source",type=Path,default=Path.home()/".kurdway"/"development.sqlite3")
    i=sub.add_parser("import");i.add_argument("input",type=Path)
    sub.add_parser("report");sub.add_parser("test")
    a=p.parse_args()
    if a.action=="export":export(a.source,a.output)
    elif a.action=="import":load(a.input)
    elif a.action=="report":report()
    else:selftest()
if __name__=="__main__":main()
