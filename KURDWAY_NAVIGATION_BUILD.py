#!/usr/bin/env python3
"""KURDWAY navigation package: real catalogue search and portable offline catalogue.
No fabricated routes. Routing engines and offline basemap downloads remain separate.
"""
from pathlib import Path
from datetime import datetime,timezone
import subprocess,sys,shutil
ROOT=Path(__file__).resolve().parent
MARK="KURDWAY NAVIGATION BUILD 1"
SEARCH=r'''
"""Search existing public OSM mountain and settlement observations."""
import json,unicodedata,math
from contextlib import closing
from fastapi import APIRouter,Request,Query,HTTPException
from database import connect
from geography import BOXES
router=APIRouter()
CATEGORIES={"all","mountain","city","town","village","hamlet"}
def normalized(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
def search_rows(db,q,region,category,language,limit):
    needle=normalized(q.strip())
    matches=[]
    for table,kindcol,tagscol in (("geographic_peaks","'mountain'","tags"),("geographic_places","kind","names")):
        sql=f"SELECT region,osm_id,latitude,longitude,{kindcol},{tagscol} FROM {table} WHERE (?='all' OR region=?)"
        for r,i,lat,lon,kind,raw in db.execute(sql,(region,region)):
            if category!="all" and category!=kind:continue
            if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (lat,lon)) or abs(lat)>90 or abs(lon)>180:continue
            try: tags=json.loads(raw)
            except (TypeError,ValueError):continue
            if not isinstance(tags,dict):continue
            names=[v for k,v in tags.items() if (k=="name" or k.startswith("name:") or k=="alt_name") and isinstance(v,str) and v.strip()]
            if not names:continue
            values=[normalized(v) for v in names]
            rank=0 if needle in values else 1 if any(v.startswith(needle) for v in values) else 2 if any(needle in v for v in values) else 3
            if rank==3 and needle!=kind:continue
            name=tags.get("name:"+language) or tags.get("name") or names[0]
            if not isinstance(name,str):name=names[0]
            p={"name":name,"region":r,"category":kind,"osm_type":"node","osm_id":str(i),"verification":"unverified","navigation_verified":False,"position_type":"mapped_point","source":"OpenStreetMap","source_url":f"https://www.openstreetmap.org/node/{i}"}
            if isinstance(tags.get("ele"),str):p["ele"]=tags["ele"]
            matches.append((rank,name.casefold(),str(i),{"type":"Feature","id":f"{r}:{kind}:{i}","geometry":{"type":"Point","coordinates":[lon,lat]},"properties":p}))
    matches.sort(key=lambda x:x[:3])
    return [x[3] for x in matches[:limit]]
@router.get("/api/geography/search")
def search(request:Request,q:str=Query(min_length=2,max_length=100),region:str="all",category:str="all",language:str="en",limit:int=Query(30,ge=1,le=60)):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):raise HTTPException(403)
    if region not in {"all",*BOXES} or language not in {"en","ckb","ku","fa","ar","tr"}:raise HTTPException(422,"Invalid filter")
    if category not in CATEGORIES:
        return {"type":"FeatureCollection","features":[],"coverage":"Category not imported in this preview"}
    if len(q.strip())<2:raise HTTPException(422,"Enter a search term")
    with closing(connect()) as db:rows=search_rows(db,q,region,category,language,limit)
    return {"type":"FeatureCollection","features":rows,"attribution":"© OpenStreetMap contributors (ODbL)","coverage":"Existing imported peaks and settlements only; not verified trailheads"}
@router.get("/api/geography/coverage")
def coverage(request:Request):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):raise HTTPException(403)
    with closing(connect()) as db:
        counts={r:{"mountains":0,"settlements":0} for r in BOXES}
        for t,k in (("geographic_peaks","mountains"),("geographic_places","settlements")):
            for r,n in db.execute(f"SELECT region,count(*) FROM {t} GROUP BY region"):
                if r in counts:counts[r][k]=n
    return {"regions":counts,"offline_basemap":False,"verified_routes":False}
'''
TEST=r'''
import sqlite3,json
from geographic_search import search_rows
def test_navigation_search_real_rows():
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE geographic_peaks(region,osm_id,latitude,longitude,tags)")
    db.execute("CREATE TABLE geographic_places(region,osm_id,latitude,longitude,kind,names)")
    db.execute("INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",("iq",1,36,44,json.dumps({"name":"Halgurd","name:ckb":"هەڵگورد","ele":"3607"})))
    db.execute("INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",("iq",2,36,44,"city",json.dumps({"name":"Erbil","name:ckb":"هەولێر"})))
    assert search_rows(db,"هەولێر","iq","city","ckb",30)[0]["properties"]["name"]=="هەولێر"
    assert search_rows(db,"halgurd","ir","all","en",30)==[]
    f=search_rows(db,"halgurd","all","mountain","en",30)[0]
    assert f["geometry"]["coordinates"]==[44,36]
    assert f["properties"]["navigation_verified"] is False
    assert search_rows(db,"unknown","all","all","en",30)==[]
'''
OFFLINE=r'''
// KURDWAY NAVIGATION BUILD 1: explicitly save public search results only.
const kwNavBox=mk('div');kwNavBox.className='panel';
const kwNavInfo=mk('p','Offline search: save an individual search for use without internet. This is not an offline map.');
const kwNavSave=mk('button','Save current results offline');kwNavSave.type='button';kwNavSave.disabled=true;
const kwNavDelete=mk('button','Delete saved search');kwNavDelete.type='button';
kwNavBox.append(kwNavInfo,kwNavSave,kwNavDelete);by('results').after(kwNavBox);
let kwNavLast=null;
const kwNavKey='kurdway-public-search-v1';
kwNavSave.onclick=()=>{try{if(!kwNavLast)throw Error();localStorage.setItem(kwNavKey,JSON.stringify(kwNavLast));kwNavInfo.textContent='Public search saved on this device. No offline route guidance.'}catch(e){kwNavInfo.textContent='Unable to save search.'}};
kwNavDelete.onclick=()=>{try{localStorage.removeItem(kwNavKey);kwNavInfo.textContent='Saved search deleted.'}catch(e){kwNavInfo.textContent='Unable to delete saved search.'}};
const kwOriginalLookup=lookup;
lookup=async(q,signal)=>{
 kwNavLast=null;kwNavSave.disabled=true;
 const key=[q,by('region').value,by('category').value].join('|');
 try{const data=await kwOriginalLookup(q,signal);if(signal.aborted)throw new DOMException('Aborted','AbortError');if(data.type==='FeatureCollection'&&Array.isArray(data.features)&&data.features.length<=60){kwNavLast={key,data,savedAt:new Date().toISOString()};kwNavSave.disabled=false;kwNavInfo.textContent='Online catalogue results. Save for offline access.'}return data}
 catch(e){if(signal.aborted)throw e;let saved;try{saved=JSON.parse(localStorage.getItem(kwNavKey)||'null')}catch(err){}if(saved?.key===key&&saved.data?.type==='FeatureCollection'&&Array.isArray(saved.data.features)){kwNavInfo.textContent='Saved catalogue results from '+saved.savedAt+'. No offline map or weather.';return saved.data}throw e}
};
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    files=("server.py","outdoor.html","platform_preview.py","geographic_search.py","test_navigation_build.py")
    old={n:(ROOT/n).read_text() if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source")
    if MARK in old["outdoor.html"]:
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("NAVIGATION BUILD ALREADY INSTALLED");return
    if old["geographic_search.py"] is not None or old["test_navigation_build.py"] is not None:raise SystemExit("Existing search files require review")
    new=dict(old)
    new["geographic_search.py"]=SEARCH
    new["test_navigation_build.py"]=TEST
    s=old["server.py"]
    anchor="app.include_router(geography_router)"
    if s.count(anchor)!=1:raise SystemExit("Unexpected server structure")
    new["server.py"]=s.replace(anchor,anchor+"\nfrom geographic_search import router as search_router\napp.include_router(search_router)")
    new["platform_preview.py"]=old["platform_preview.py"].replace('"/api/geography/search","/api/weather"','"/api/geography/search","/api/geography/coverage","/api/weather"')
    s=old["outdoor.html"]
    if s.count("</script></body></html>")!=1:raise SystemExit("Unexpected HTML")
    new["outdoor.html"]=s.replace("</script></body></html>",OFFLINE+"\n</script></body></html>")
    backup=Path.home()/"kurdway-backups"/("NAVIGATION-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for n,v in old.items():
        if v is not None:shutil.copy2(ROOT/n,backup/n)
    print("BACKUP:",backup,flush=True)
    try:
        for n,v in new.items():
            (ROOT/n).write_text(v.rstrip()+"\n",encoding="utf-8")
            if n.endswith(".py"):compile(v,n,"exec")
        import tempfile
        from html.parser import HTMLParser
        class Scripts(HTMLParser):
            active=False
            code=""
            def handle_starttag(self,t,a):
                if t=="script" and "src" not in dict(a):self.active=True
            def handle_endtag(self,t):
                if t=="script":self.active=False
            def handle_data(self,d):
                if self.active:self.code+=d+"\n"
        p=Scripts();p.feed(new["outdoor.html"])
        with tempfile.NamedTemporaryFile(mode="w",suffix=".js") as f:
            f.write(p.code);f.flush();subprocess.run(["node","--check",f.name],check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for n,v in old.items():
            if v is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(v)
        print("NAVIGATION BUILD FAILED — source restored",file=sys.stderr);raise
    print("NAVIGATION BUILD PASS — restart server to load new search API")
    print("Real imported data only. Offline basemap and local routing engine not installed by this package.")
if __name__=="__main__":main()
