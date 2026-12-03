#!/usr/bin/env python3
"""Offline route viewer: explicit local save, GPS position, reverse trace, portable backup.
No basemap or offline routing engine is supplied. No claims of safe navigation.
"""
from pathlib import Path
import subprocess,sys,shutil
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
HTML=r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>KURDWAY Offline Routes</title><link rel="stylesheet" href="/offline-routes.css"></head><body><main><header><a href="/maps">← KURDWAY Maps</a><small>by Sulli Kurd</small></header><h1>Offline routes</h1><p>Saved route lines only. No background map, live weather, rescue connection, automatic rerouting or verified trail safety. Carry an independent map and navigation equipment.</p><p id="cache" role="status">Offline availability not checked.</p><button id="prepare">Prepare this page for offline use</button><section><label for="routes">Saved routes on this device</label><select id="routes"></select><button id="remove">Delete selected route</button><button id="reverse">Reverse route view</button><button id="export">Export private route JSON</button><label for="import">Restore private route JSON</label><input id="import" type="file" accept=".json,application/json"><p id="details"></p></section><section><canvas id="plot" width="640" height="480" aria-label="Schematic route line without basemap"></canvas><p>North up · route line only · not a topographic map</p><button id="gps">Start GPS</button><button id="stop">Stop GPS</button><p id="position" role="status">GPS off</p><p id="notice" role="status"></p></section><p>Routes remain in browser storage until deleted or cleared by the device. Export a copy before travel. Keep this page visible while using GPS.</p></main><script src="/offline-routes.js" defer></script></body></html>'''
CSS=r'''*{box-sizing:border-box}body{margin:0;background:#f4f6ef;color:#183d2d;font:16px system-ui,sans-serif}main{max-width:760px;margin:auto;padding:18px}header{display:flex;justify-content:space-between;align-items:center}a{color:inherit}section{background:white;border:1px solid #d5ddd4;border-radius:16px;padding:15px;margin:12px 0}label{display:block;font-weight:650;margin-top:12px}select,input{width:100%;font:inherit;margin:8px 0}button,select{min-height:44px;font:inherit;border:1px solid #9fae9f;border-radius:9px;padding:8px 12px}button{background:#183d2d;color:white;margin:4px;cursor:pointer}button:disabled{opacity:.5}canvas{width:100%;height:auto;background:#edf2ed;border-radius:12px}p{line-height:1.55;overflow-wrap:anywhere}:focus-visible{outline:3px solid #b88913;outline-offset:3px}'''
JS=r'''
'use strict';
(()=>{
const KEY='kurdway-offline-routes-v1',MAX=10,MAXPTS=20000;
const by=id=>document.getElementById(id);
function valid(r){
 if(!r||typeof r.name!=='string'||r.name.length>80||typeof r.id!=='string'||r.id.length>100||typeof r.savedAt!=='string'||!Number.isFinite(Date.parse(r.savedAt)))return false;
 if(!Number.isFinite(r.distance_m)||r.distance_m<0)return false;
 const a=r.lines;if(!Array.isArray(a)||!a.length||a.length>100||a.reduce((n,l)=>n+(Array.isArray(l)?l.length:MAXPTS+1),0)>MAXPTS)return false;
 return a.every(l=>Array.isArray(l)&&l.length>=2&&l.every(p=>Array.isArray(p)&&p.length===2&&Number.isFinite(p[0])&&Math.abs(p[0])<=180&&Number.isFinite(p[1])&&Math.abs(p[1])<=90));
}
function read(){const a=JSON.parse(localStorage.getItem(KEY)||'[]');if(!Array.isArray(a)||a.length>MAX||!a.every(valid))throw Error('Invalid saved routes');return a}
function write(a){if(a.length>MAX||!a.every(valid))throw Error('Invalid route or storage limit');const raw=JSON.stringify(a);if(raw.length>2000000)throw Error('Route storage limit reached');localStorage.setItem(KEY,raw)}
window.KurdwayOfflineRoutes={save(route,name){
 const g=route?.geometry;if(!g||!['LineString','MultiLineString'].includes(g.type))throw Error('Calculate or import a route first');
 const r={id:crypto.randomUUID(),name:String(name||'My route').slice(0,80),savedAt:new Date().toISOString(),distance_m:route.distance_m,lines:(g.type==='LineString'?[g.coordinates]:g.coordinates).map(l=>l.map(p=>p.slice(0,2)))};
 const a=read();if(a.length>=MAX)throw Error('Delete an old offline route first');write([...a,r]);return r.id;
}};
if(!by('routes'))return;
let selected=null,reverse=false,watch=null,pos=null;
const notice=t=>by('notice').textContent=t;
function list(preferred){
 try{const a=read();by('routes').replaceChildren();for(const r of a){const o=document.createElement('option');o.value=r.id;o.textContent=r.name+' · '+(r.distance_m/1000).toFixed(2)+' km';by('routes').append(o)}
 if(preferred&&a.some(r=>r.id===preferred))by('routes').value=preferred;select();
 }catch(e){notice(e.message)}
}
function select(){selected=read().find(r=>r.id===by('routes').value)||null;reverse=false;render()}
function gap(p,a,b){
 const rad=Math.PI/180,k=6371000*rad,c=Math.cos(p[1]*rad);
 const xy=q=>[(((q[0]-p[0]+540)%360)-180)*k*c,(q[1]-p[1])*k];
 const x=xy(a),y=xy(b),dx=y[0]-x[0],dy=y[1]-x[1],t=Math.max(0,Math.min(1,-(x[0]*dx+x[1]*dy)/(dx*dx+dy*dy||1)));return Math.hypot(x[0]+t*dx,x[1]+t*dy)
}
function render(){
 const c=by('plot'),ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height);
 for(const id of ['remove','reverse','export','gps'])by(id).disabled=!selected;
 if(!selected){by('details').textContent='No saved route. Calculate a route online and explicitly save it from Maps.';return}
 const lines=reverse?selected.lines.slice().reverse().map(l=>l.slice().reverse()):selected.lines;
 const pts=lines.flat(),first=pts[0],last=pts[pts.length-1],cos=Math.max(.01,Math.cos(first[1]*Math.PI/180));
 const xy=p=>[(((p[0]-first[0]+540)%360)-180)*cos,p[1]-first[1]];
 const all=pts.map(xy);let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
 for(const [x,y] of all){minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y)}
 const scale=Math.min((c.width-80)/Math.max(.0001,maxX-minX),(c.height-80)/Math.max(.0001,maxY-minY));
 const map=p=>{const [x,y]=xy(p);return [c.width/2+(x-(minX+maxX)/2)*scale,c.height/2-(y-(minY+maxY)/2)*scale]};
 ctx.strokeStyle='#183d2d';ctx.lineWidth=4;ctx.lineJoin='round';
 for(const l of lines){ctx.beginPath();l.forEach((p,i)=>{const [x,y]=map(p);if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y)});ctx.stroke()}
 function dot(p,color,label){const [x,y]=map(p);if(x<0||x>c.width||y<0||y>c.height)return;ctx.beginPath();ctx.fillStyle=color;ctx.arc(x,y,7,0,Math.PI*2);ctx.fill();ctx.font='16px system-ui';ctx.fillText(label,Math.min(c.width-70,x+10),Math.max(18,y-10))}
 dot(first,'#187e47','Start');dot(last,'#b52f35','End');
 ctx.fillStyle='#183d2d';ctx.font='20px system-ui';ctx.fillText('N ↑',12,26);
 by('details').textContent=selected.name+' · '+(selected.distance_m/1000).toFixed(2)+' km · '+(reverse?'Reverse view':'Original direction')+' · saved '+selected.savedAt+' · unverified';
 if(pos){
  dot(pos.p,'#235bc2','GPS');let d=Infinity;for(const l of lines)for(let i=1;i<l.length;i++)d=Math.min(d,gap(pos.p,l[i-1],l[i]));
  const age=Math.max(0,Math.round((Date.now()-pos.t)/1000));
  by('position').textContent='GPS accuracy ±'+Math.round(pos.accuracy)+' m · nearest route line '+Math.round(d)+' m · fix age '+age+' s. '+(age>30?'Position may be stale.':pos.accuracy>50?'Low accuracy; deviation uncertain.':d>Math.max(60,pos.accuracy*2)?'Possible deviation — stop and check your surroundings.':'Near route line; not proof of safe passage.');
 }
}
function stop(){if(watch!==null)navigator.geolocation.clearWatch(watch);watch=null;pos=null;by('position').textContent='GPS off';render()}
by('routes').onchange=()=>{stop();select()};
by('reverse').onclick=()=>{reverse=!reverse;render()};
by('remove').onclick=()=>{if(!selected||!confirm('Delete this route from this browser?'))return;try{stop();write(read().filter(r=>r.id!==selected.id));list();notice('Route deleted.')}catch(e){notice(e.message)}};
by('export').onclick=()=>{if(!selected)return;const u=URL.createObjectURL(new Blob([JSON.stringify({format:'kurdway-private-route-v1',route:selected})],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='kurdway-private-route.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
by('import').onchange=async e=>{try{const f=e.target.files[0];if(!f)return;if(f.size>2000000)throw Error('File too large');const v=JSON.parse(await f.text());if(v.format!=='kurdway-private-route-v1'||!valid(v.route))throw Error('Invalid route backup');const r={...v.route,id:crypto.randomUUID()};write([...read(),r]);list(r.id);notice('Private route restored.')}catch(err){notice(err.message)}finally{e.target.value=''}};
by('gps').onclick=()=>{if(watch!==null||!selected)return;if(!navigator.geolocation){notice('GPS unavailable');return}watch=navigator.geolocation.watchPosition(p=>{pos={p:[p.coords.longitude,p.coords.latitude],accuracy:p.coords.accuracy,t:p.timestamp};render()},e=>{stop();notice('GPS unavailable: '+e.message)},{enableHighAccuracy:true,maximumAge:5000,timeout:20000})};
by('stop').onclick=stop;document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});window.addEventListener('pagehide',stop);
setInterval(()=>{if(pos)render()},5000);
by('prepare').onclick=async()=>{try{if(!navigator.serviceWorker||!window.caches)throw Error('Offline storage unavailable');const reg=await navigator.serviceWorker.register('/offline-routes-sw.js',{scope:'/offline-routes'});let worker=reg.installing||reg.waiting||reg.active;if(!worker)throw Error('Offline worker missing');if(worker.state!=='activated')await new Promise((ok,bad)=>{const timer=setTimeout(()=>bad(Error('Offline preparation not confirmed')),20000);worker.addEventListener('statechange',()=>{if(worker.state==='activated'){clearTimeout(timer);ok()}else if(worker.state==='redundant'){clearTimeout(timer);bad(Error('Offline preparation failed'))}})});const cache=await caches.open('kurdway-offline-route-shell-v1');for(const p of ['/offline-routes','/offline-routes.js','/offline-routes.css'])if(!await cache.match(p))throw Error('Offline shell incomplete');by('cache').textContent='Offline page files saved. Reload this page and test airplane mode before departure.'}catch(e){by('cache').textContent=e.message}};
list();
})();
'''
SW=r'''
'use strict';
const CACHE='kurdway-offline-route-shell-v1',SHELL=['/offline-routes','/offline-routes.js','/offline-routes.css'];
self.addEventListener('install',e=>e.waitUntil((async()=>{const c=await caches.open(CACHE);await c.addAll(SHELL.map(p=>new Request(p,{credentials:'omit',cache:'reload',redirect:'error'})));await self.skipWaiting()})()));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==self.location.origin||u.search||!SHELL.includes(u.pathname))return;e.respondWith((async()=>{try{const r=await fetch(e.request,{credentials:'omit',redirect:'error'});if(r.ok)return r}catch(_){}return await caches.match(u.pathname,{cacheName:CACHE})||Response.error()})())});
'''
TEST=r'''
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed
ROOT=Path(__file__).resolve().parent
def test_offline_route_shell():
    c=TestClient(app,base_url="http://localhost")
    for p in ("/offline-routes","/offline-routes.js","/offline-routes.css","/offline-routes-sw.js"):
        assert c.get(p).status_code==200
        assert preview_allowed("GET",p)
        assert not preview_allowed("POST",p)
    assert "connect-src 'none'" in c.get("/offline-routes").headers["content-security-policy"]
def test_route_storage_and_privacy():
    s=(ROOT/"offline-routes.js").read_text()
    assert "watchPosition" in s and "clearWatch" in s and "localStorage" in s
    assert "fetch(" not in s and "XMLHttpRequest" not in s
    assert "saveOfflineRoute" in (ROOT/"route-ui.js").read_text()
    assert "offline-routes.js" in (ROOT/"maps.html").read_text()
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    files=("server.py","platform_preview.py","maps.html","route-ui.js","offline-routes.html","offline-routes.js","offline-routes.css","offline-routes-sw.js","test_offline_routes.py")
    old={n:(ROOT/n).read_text() if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source")
    if old["offline-routes.html"] is not None:
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("OFFLINE BUILD ALREADY INSTALLED");return
    if any(old[n] is not None for n in files[4:]):raise SystemExit("Existing offline assets require review")
    new=dict(old);new.update(dict(zip(files[4:],(HTML,JS,CSS,SW,TEST))))
    anchor='@app.get("/{name}")'
    route='''@app.get("/offline-routes")
def offline_routes():
    path=ROOT/"offline-routes.html"
    if not path.is_file() or path.is_symlink():raise HTTPException(404)
    return FileResponse(path,media_type="text/html",headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'none'; worker-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

'''
    if old["server.py"].count(anchor)!=1:raise SystemExit("Unexpected server")
    new["server.py"]=old["server.py"].replace(anchor,route+anchor).replace('"media-studio.css",','"media-studio.css", "offline-routes.js", "offline-routes.css", "offline-routes-sw.js",',1)
    new["platform_preview.py"]=old["platform_preview.py"].replace('PUBLIC=frozenset({','PUBLIC=frozenset({"/offline-routes","/offline-routes.js","/offline-routes.css","/offline-routes-sw.js",',1)
    anchor='<button id="exportRoute" disabled>Export GPX</button>'
    if old["maps.html"].count(anchor)!=1:raise SystemExit("Unexpected map markup")
    new["maps.html"]=old["maps.html"].replace(anchor,anchor+'<button id="saveOfflineRoute">Save calculated route offline</button><a href="/offline-routes">Open offline routes</a>').replace('<script defer src="/route-ui.js?v=5404">','<script defer src="/offline-routes.js"></script><script defer src="/route-ui.js?v=5405">')
    anchor="function validPoint(p)"
    if old["route-ui.js"].count(anchor)!=1:raise SystemExit("Unexpected route script")
    new["route-ui.js"]=old["route-ui.js"].replace(anchor,"el('saveOfflineRoute').onclick=()=>{try{if(!confirm('Save this route privately in this browser?'))return;window.KurdwayOfflineRoutes.save(route,el('planName').value);notice('Route saved. Open Offline routes and prepare the page before travel.');}catch(e){notice(e.message);}};\n"+anchor)
    backup=Path.home()/"kurdway-backups"/("OFFLINE-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for n,v in old.items():
        if v is not None:shutil.copy2(ROOT/n,backup/n)
    try:
        for n,v in new.items():(ROOT/n).write_text(v.rstrip()+"\n",encoding="utf-8")
        for n in ("offline-routes.js","offline-routes-sw.js","route-ui.js"):subprocess.run(["node","--check",n],cwd=ROOT,check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for n,v in old.items():
            if v is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(v)
        raise
    print("OFFLINE BUILD PASS — restart preview; test airplane mode on device")
    print("Saved route lines only; no offline basemap or offline rerouting.")
if __name__=="__main__":main()
