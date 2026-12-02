#!/usr/bin/env python3
"""Consolidated KURDWAY design integration for V54.3 development branch.
Preserves existing API, database, authentication and map engine.
"""
from pathlib import Path
from datetime import datetime, timezone
from html.parser import HTMLParser
import subprocess, sys, tempfile, os, shutil

ROOT=Path(__file__).resolve().parent
MARK="KURDWAY DESIGN BUILD 1"
FILES=("outdoor.html","maps.html","maps.css","maps.js","route-ui.js","maps-sw.js","test_offline_catalogue.py")
def run(*args):
    subprocess.run(args,cwd=ROOT,check=True)
def replace(s,a,b):
    if s.count(a)!=1:
        raise RuntimeError("Unexpected source: "+a[:100])
    return s.replace(a,b,1)
def write(p,s):
    fd,n=tempfile.mkstemp(dir=p.parent,prefix=".kw-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(s)
        os.chmod(n,p.stat().st_mode & 0o777)
        os.replace(n,p)
    finally:
        if os.path.exists(n):os.unlink(n)

MAP_CSS="""
/* KURDWAY DESIGN BUILD 1 */
:root{--kw-navy:#202e5c;--kw-yellow:#ffdb65}
html:not([data-theme=dark]) body{font-family:Poppins,system-ui,sans-serif;color:var(--kw-navy);background:#fff}
html:not([data-theme=dark]) :is(#simpleDirections,#explorePanel,#planPanel,#gpsPanel,#layerPanel,.app-nav){background:#fff;color:var(--kw-navy);border-color:#dbe0ed;border-radius:18px}
html:not([data-theme=dark]) :is(.primary-action,#followRoute){background:var(--kw-navy);color:white}
html:not([data-theme=dark]) #quickPlan{background:var(--kw-yellow);color:var(--kw-navy)}
html:not([data-theme=dark]) :is(.app-nav button[aria-expanded=true],#routeActivity){background:#e9edf6;color:var(--kw-navy)}
.kw-directions-toggle{display:block;width:100%;font-weight:700;text-align:start;min-height:44px;margin-bottom:6px}
#simpleDirections[data-collapsed=true]>*:not(.kw-directions-toggle){display:none!important}
#simpleDirections[data-collapsed=true]{padding:5px 10px}
@media(max-width:700px){#simpleDirections{max-height:38dvh;width:calc(100% - 24px)}.app-nav button,.app-nav a{min-height:48px}.direction-row input{font-size:16px}}
"""
MAP_JS="""
// KURDWAY DESIGN BUILD 1
(()=>{
 const box=by('simpleDirections'),toggle=document.createElement('button');
 toggle.type='button';toggle.className='kw-directions-toggle';
 function collapse(value){box.dataset.collapsed=String(value);toggle.textContent=value?'Plan route · Show controls':'Plan route · Hide controls';toggle.setAttribute('aria-expanded',String(!value))}
 toggle.onclick=()=>collapse(box.dataset.collapsed!=='true');box.prepend(toggle);collapse(false);
 const p=new URLSearchParams(location.search),region=p.get('region'),activity=p.get('activity');
 if(['iq','ir','tr','sy'].includes(region)){by('region').value=region;by('region').dispatchEvent(new Event('change'))}
 if(['walking','hiking','cycling','mtb','running'].includes(activity))by('routeActivity').value=activity;
 if(p.get('intent')!=='plan'||!p.has('lat')||!p.has('lon'))return;
 const lat=Number(p.get('lat')),lon=Number(p.get('lon'));
 if(!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>90||Math.abs(lon)>180)return;
 window.addEventListener('DOMContentLoaded',()=>window.dispatchEvent(new CustomEvent('kurdway:destination-from-explore',{detail:{lat,lon,title:(p.get('q')||'Destination').slice(0,100),activity}})),{once:true});
})();
"""
ROUTE_JS="""
// KURDWAY DESIGN BUILD 1: no automatic GPS permission request.
window.addEventListener('kurdway:destination-from-explore',e=>{
 const p=e.detail;
 if(!p||!validPoint(p)||picking||!startEndpointMode())return;
 endpointGeneration++;invalidate();destination=null;selectedPlan=null;
 endpointDraft.From=null;el('routeFrom').value='';
 if(['walking','hiking','cycling','mtb','running'].includes(p.activity))el('routeActivity').value=p.activity;
 endpointSet('To',{lat:p.lat,lon:p.lon},p.title);
 endpointMsg('Destination selected. Choose a start location or pick it on the map. Route not yet calculated.');
});
"""
OUT_CSS="""
/* KURDWAY DESIGN BUILD 1 */
[hidden]{display:none!important}
#explore-screen .region .cover{height:clamp(170px,24vw,270px)}
#explore-screen .region div:last-child{display:flex;flex-direction:column;gap:5px}
#explore-screen .region div:last-child:after{content:'View destinations';align-self:flex-start;background:#202e5c;color:white;border-radius:9px;padding:8px 13px;font-size:13px;margin-top:7px}
.destination .dest-start{background:#ffdb65;color:#202e5c}
.destination .dest-tile:disabled:after{content:'Unavailable';font-size:10px}
.destination .service-tile{min-height:120px}
#explore-screen .head{margin-top:18px}
@media(max-width:650px){#explore-screen .region .cover{height:210px}.destination h1{font-size:29px}.dest-tile{min-height:96px}.hero h1{font-size:23px}}
"""
class Parser(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=[];self.scripts=[];self.active=False
    def handle_starttag(self,t,a):
        a=dict(a)
        if "id" in a:self.ids.append(a["id"])
        if t=="script" and "src" not in a:self.active=True;self.scripts.append("")
    def handle_endtag(self,t):
        if t=="script":self.active=False
    def handle_data(self,d):
        if self.active:self.scripts[-1]+=d
def verify():
    for name in ("maps.js","route-ui.js","maps-sw.js"):run("node","--check",name)
    for name in ("outdoor.html","maps.html"):
        p=Parser();p.feed((ROOT/name).read_text())
        assert len(p.ids)==len(set(p.ids)), "Duplicate HTML IDs in "+name
        for script in p.scripts:
            with tempfile.NamedTemporaryFile(suffix=".js",mode="w",encoding="utf-8") as f:
                f.write(script);f.flush();run("node","--check",f.name)
    run(sys.executable,"-m","pytest","-q")
    run("git","diff","--check")
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    if not shutil.which("node"):raise SystemExit("Node.js required")
    for n in FILES:
        if not (ROOT/n).is_file() or (ROOT/n).is_symlink():raise SystemExit("Unsafe/missing source "+n)
    old={n:(ROOT/n).read_text(encoding="utf-8") for n in FILES}
    if MARK in old["maps.css"]:
        verify();print("DESIGN BUILD ALREADY INSTALLED — CHECKS PASS");return
    if "V54.3" not in old["outdoor.html"] or "V54.3 Destination handoff" not in old["maps.js"]:raise SystemExit("V54.3 baseline required")
    new=dict(old)
    new["maps.css"]+=MAP_CSS
    new["maps.js"]+=MAP_JS
    new["route-ui.js"]=replace(old["route-ui.js"],"window.addEventListener('kurdway:navigate-place'",ROUTE_JS+"\nwindow.addEventListener('kurdway:navigate-place'")
    m=old["maps.html"]
    m=replace(m,"KURDWAY Navigation V31","KURDWAY · Tracks")
    m=replace(m,'<a href="/"><img src="/brand-logo"','<a href="/outdoor.html#home"><img src="/brand-logo"')
    for a,b in (("/maps.css?v=30","/maps.css?v=5404"),("/maps.js?v=31","/maps.js?v=5404"),("/route-ui.js?v=31","/route-ui.js?v=5404")):m=replace(m,a,b)
    new["maps.html"]=m
    new["maps-sw.js"]=replace(old["maps-sw.js"],"kurdway-map-shell-v18","kurdway-map-shell-v19")
    new["test_offline_catalogue.py"]=replace(old["test_offline_catalogue.py"],"kurdway-map-shell-v18","kurdway-map-shell-v19")
    s=old["outdoor.html"]
    s=replace(s,"</style>",OUT_CSS+"\n</style>")
    s=replace(s,"KURDWAY Hiking · V54.3","KURDWAY Hiking · Design Build 1")
    s=replace(s,"V54.3 · Hiking destinations","Design Build 1 · Hiking destinations")
    s=replace(s,"start.href=mapURL;","start.href=mapURL+'&intent=plan&activity=hiking';")
    s=replace(s,"a.href='/maps?region='+id;","a.href='#explore';a.addEventListener('click',()=>{by('region').value=id;by('category').value='mountain';by('query').value='';schedule()});")
    # Cloned gallery cards need their own listener because cloneNode does not copy listeners.
    s=replace(s,"const card=region.cloneNode(true);","const card=region.cloneNode(true);card.addEventListener('click',()=>region.click());")
    for label,activity in (("Hike","hiking"),("Cycling","cycling")):
        symbol={"Hike":"🥾","Cycling":"🚲"}[label]
        s=replace(s,'<a href="/maps">\n        <span>'+symbol+'</span>'+label,'<a href="/maps?activity='+activity+'">\n        <span>'+symbol+'</span>'+label)
    new["outdoor.html"]=s
    backup=Path.home()/"kurdway-backups"/("DESIGN-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for n in FILES:shutil.copy2(ROOT/n,backup/n)
    print("BACKUP:",backup,flush=True)
    try:
        for n in FILES:write(ROOT/n,new[n])
        verify()
    except BaseException:
        for n in FILES:write(ROOT/n,old[n])
        print("BUILD FAILED — original source restored",file=sys.stderr)
        raise
    print("DESIGN BUILD PASS — source installed; review git diff before commit")
if __name__=="__main__":main()
