#!/usr/bin/env python3
"""Integrate public expansion records into existing search and bounded map overlay."""
from pathlib import Path
import subprocess,sys,shutil
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
SEARCH=r'''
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
'''
JS=r'''
'use strict';
(()=>{
const el=id=>document.getElementById(id),empty=()=>({type:'FeatureCollection',features:[]});
const select=el('kwExtraCategory'),toggle=el('kwExtraEnabled'),group=el('kwExtraGroup'),info=el('kwExtraStatus'),results=el('kwExtraResults'),query=el('kwExtraQuery');
if(!select||!toggle)return;
let timer,controller,searchController,marker,selected=null;
function status(s){info.textContent=s}
function clear(){if(map?.getSource('kw-extra'))map.getSource('kw-extra').setData(empty())}
function choose(f){
 const p=f.properties||{},c=f.geometry?.coordinates;
 if(f.geometry?.type!=='Point'||!Array.isArray(c)||c.length<2||!c.slice(0,2).every(Number.isFinite))return;
 selected=f;const target=el('kwExtraSelected');target.replaceChildren();
 const title=document.createElement('strong');title.textContent=p.name||p.category||'Mapped feature';target.append(title);
 const note=document.createElement('p');note.textContent=(p.category||'')+' · '+(p.position_type==='geometry_reference'?'Geometry reference only; not a trailhead or entrance.':'Mapped point; access and safety not verified.');target.append(note);
 if(ready){if(marker)marker.remove();marker=new maplibregl.Marker({color:'#202e5c'}).setLngLat(c.slice(0,2)).addTo(map);map.flyTo({center:c.slice(0,2),zoom:Math.max(12,map.getZoom())})}
 if(p.position_type!=='geometry_reference'){
 const b=document.createElement('button');b.textContent='Plan route to mapped point';b.onclick=()=>window.dispatchEvent(new CustomEvent('kurdway:destination-from-explore',{detail:{lat:c[1],lon:c[0],title:p.name||p.category}}));target.append(b);
 }
}
function init(){
 if(map.getSource('kw-extra'))return;
 map.addSource('kw-extra',{type:'geojson',data:empty(),attribution:'© OpenStreetMap contributors (ODbL)'});
 map.addLayer({id:'kw-extra-fill',type:'fill',source:'kw-extra',filter:['==',['geometry-type'],'Polygon'],paint:{'fill-color':'#3585a3','fill-opacity':.20}});
 map.addLayer({id:'kw-extra-line',type:'line',source:'kw-extra',filter:['in',['geometry-type'],['literal',['LineString','Polygon']]],paint:{'line-color':'#287d9b','line-width':2}});
 map.addLayer({id:'kw-extra-point',type:'circle',source:'kw-extra',filter:['==',['geometry-type'],'Point'],paint:{'circle-radius':6,'circle-stroke-width':2,'circle-stroke-color':'#fff','circle-color':['match',['get','category'],'hospital','#b83245','police','#235bc2','spring','#167fa3','drinking_water','#167fa3','camp_site','#27864c','parking','#58657d','toilets','#58657d','#b47824']}});
 map.on('click','kw-extra-point',e=>{if(e.features?.length){openPanel('explorePanel');choose(e.features[0])}});
 map.on('moveend',schedule);
}
function schedule(){clearTimeout(timer);controller?.abort();timer=setTimeout(load,350)}
async function load(){
 if(!ready)return;
 try{init();if(!toggle.checked){clear();status('Extra layers off');return}
 const b=map.getBounds(),w=b.getWest(),s=b.getSouth(),e=b.getEast(),n=b.getNorth();
 if(e-w>2||n-s>2||w<-180||e>180||s<-90||n>90){clear();status('Zoom in to load local features.');return}
 const c=new AbortController();controller=c;
 const params=new URLSearchParams({west:w,south:s,east:e,north:n,region:el('region').value,category:select.value,group:group.value,limit:200});
 const res=await fetch('/api/geography/expansion?'+params,{signal:c.signal,credentials:'omit',cache:'no-store'});
 if(!res.ok)throw Error('Feature service '+res.status);
 const data=await res.json();if(c.signal.aborted)return;
 map.getSource('kw-extra').setData(data);
 status(data.features.length+' mapped features'+(data.truncated?' · zoom closer for more':'')+' · unverified');
 }catch(e){if(e.name!=='AbortError'){clear();status('Extra map data unavailable: '+e.message)}}
}
toggle.onchange=schedule;select.onchange=schedule;group.onchange=schedule;el('region').addEventListener('change',schedule);
el('kwExtraFind').onclick=async()=>{
 searchController?.abort();results.replaceChildren();const q=query.value.trim();if(q.length<2){status('Enter at least two characters');return}
 const c=new AbortController();searchController=c;
 try{const p=new URLSearchParams({q,region:el('region').value,category:select.value,language:el('language').value,limit:40});
 const res=await fetch('/api/geography/search?'+p,{signal:c.signal,credentials:'omit',cache:'no-store'});if(!res.ok)throw Error('Search '+res.status);
 const d=await res.json();if(c.signal.aborted)return;
 for(const f of d.features){const b=document.createElement('button');b.textContent=(f.properties.name||'Mapped place')+' · '+f.properties.category;b.onclick=()=>choose(f);results.append(b)}
 status(d.features.length+' matches · unverified');
 }catch(e){if(e.name!=='AbortError')status(e.message)}
};
query.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();el('kwExtraFind').click()}});
let attempts=0;const wait=setInterval(()=>{if(++attempts>120){clearInterval(wait);return}if(ready){clearInterval(wait);try{init()}catch(e){status(e.message)}}},250);
})();
'''
HTML=r'''<details id="kwExtraPanel"><summary>Nature, history &amp; facilities</summary><p>OpenStreetMap observations; not verified trailheads, access or emergency availability.</p><label><input id="kwExtraEnabled" type="checkbox"> Show extra map features</label><label for="kwExtraGroup">Map layer</label><select id="kwExtraGroup"><option value="attractions">Places and facilities</option><option value="shapes">Rivers, lakes and shapes</option></select><label for="kwExtraCategory">Category</label><select id="kwExtraCategory">__OPTIONS__</select><label for="kwExtraQuery">Search all geographic records</label><input id="kwExtraQuery" type="search" maxlength="100" placeholder="Name or category"><button id="kwExtraFind">Search</button><p id="kwExtraStatus" role="status">Extra layers off</p><div id="kwExtraResults"></div><div id="kwExtraSelected"></div></details>'''
TEST=r'''
import sqlite3,json
from KURDWAY_GEODATA_EXPANSION_BUILD import schema
from geo_expansion_search import expanded_ranked
def test_expanded_search_and_geometry_reference():
    db=sqlite3.connect(":memory:");schema(db)
    for group,typ,i,geo in [("attractions","node",1,{"type":"Point","coordinates":[44,36]}),("shapes","way",2,{"type":"LineString","coordinates":[[44,36],[44.1,36.1]]})]:
        db.execute("INSERT INTO public_geo_expansion VALUES(?,?,?,?,?,?,?,?,?,?,?)",(group,"iq",typ,i,"spring",json.dumps(geo),json.dumps({"name":"Test spring","name:ckb":"کانی"}),44,36,44.1,36.1))
    found=expanded_ranked(db,"spring","iq","spring","ckb",10)
    assert len(found)==2
    assert {x[3]["properties"]["position_type"] for x in found}=={"mapped_point","geometry_reference"}
    assert all(x[3]["properties"]["name"]=="کانی" for x in found)
    assert not expanded_ranked(db,"spring","ir","all","en",10)
def test_missing_expansion_table():
    assert expanded_ranked(sqlite3.connect(":memory:"),"spring","all","all","en",10)==[]
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    from KURDWAY_GEODATA_EXPANSION_BUILD import CATEGORIES
    files=("geographic_search.py","maps.html","server.py","platform_preview.py","geo_expansion_search.py","map-expansion.js","test_map_expansion.py")
    old={n:(ROOT/n).read_text() if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source")
    if old["geo_expansion_search.py"] is not None:
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("MAP INTEGRATION ALREADY INSTALLED");return
    if any(old[n] is not None for n in files[4:]):raise SystemExit("Existing assets need review")
    def replace(s,a,b):
        if s.count(a)!=1:raise ValueError("Unexpected anchor: "+a)
        return s.replace(a,b,1)
    s=old["geographic_search.py"]
    s=replace(s,"from geography import BOXES","from geography import BOXES\nfrom geo_expansion_search import expanded_ranked\nfrom KURDWAY_GEODATA_EXPANSION_BUILD import CATEGORIES as EXTRA_CATEGORIES")
    s=replace(s,'CATEGORIES={"all","mountain","city","town","village","hamlet"}','CATEGORIES={"all","mountain","city","town","village","hamlet"} | EXTRA_CATEGORIES')
    s=replace(s,"    matches.sort(key=lambda x:x[:3])","    matches.extend(expanded_ranked(db,q,region,category,language,limit))\n    matches.sort(key=lambda x:x[:3])")
    s=replace(s,"Existing imported peaks and settlements only; not verified trailheads","Imported peaks, settlements, interest points and geometry references; not verified trailheads")
    options=''.join(f'<option value="{k}">{k.replace("_"," ").title()}</option>' for k in ["all",*sorted(CATEGORIES|{"mountain","city","town","village","hamlet"})])
    h=replace(old["maps.html"],'<p id="count" role="status"></p>',HTML.replace("__OPTIONS__",options)+'<p id="count" role="status"></p>')
    h=replace(h,"</body>",'<script defer src="/map-expansion.js?v=1"></script></body>')
    new={**old,"geographic_search.py":s,"maps.html":h,"server.py":replace(old["server.py"],'"offline-routes-sw.js",','"offline-routes-sw.js", "map-expansion.js",'),"platform_preview.py":replace(old["platform_preview.py"],'PUBLIC=frozenset({','PUBLIC=frozenset({"/map-expansion.js",'),"geo_expansion_search.py":SEARCH,"map-expansion.js":JS,"test_map_expansion.py":TEST}
    backup=Path.home()/"kurdway-backups"/("MAP-INTEGRATION-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"));backup.mkdir(parents=True,mode=0o700)
    for n,v in old.items():
        if v is not None:shutil.copy2(ROOT/n,backup/n)
    try:
        for n,v in new.items():(ROOT/n).write_text(v.rstrip()+"\n",encoding="utf-8")
        subprocess.run(["node","--check","map-expansion.js"],cwd=ROOT,check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for n,v in old.items():
            if v is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(v)
        raise
    print("MAP INTEGRATION BUILD PASS — restart preview; verify in browser")
if __name__=="__main__":main()
