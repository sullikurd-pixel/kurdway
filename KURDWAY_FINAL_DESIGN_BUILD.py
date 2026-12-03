#!/usr/bin/env python3
"""Reference-inspired mobile layout; preserves live search, routing and tools."""
from pathlib import Path
import subprocess,sys,shutil
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
CSS=r'''
/* FINAL DESIGN: original four-screen reference */
:root{--g:#202e5c;--gold:#ffdb65;--muted:#64748b;font-family:Poppins,system-ui,sans-serif;background:#ebffbd}
body{max-width:480px;margin:auto;background:#fff;min-height:100dvh;padding-bottom:85px}
header,main{max-width:480px;padding:14px 16px}
header{border:0;background:#fff;position:sticky;top:0;z-index:12}
.brand{font-size:15px;letter-spacing:0}.brand img{width:37px;height:37px}
.hero{background:#fff;min-height:218px;padding:0;gap:12px;grid-template-columns:1.05fr 1fr}
.hero h1{font-size:20px;line-height:1.55;font-weight:650;letter-spacing:-.02em}
.hero img{height:205px;border-radius:48% 48% 20% 20%;object-fit:cover}
.hero p{font-size:12px}.hero .eyebrow{display:none}
.hero .btn{background:transparent;color:#202e5c;padding:0;font-size:12px;justify-content:flex-start}
.head h2{font-size:21px;font-weight:550;letter-spacing:0}
.home-gallery{grid-template-rows:100px 100px}.home-gallery .region div:last-child{background:#202e5cc0}
#explore-screen .regions{display:grid;grid-template-columns:1fr;gap:24px;overflow:visible}
#explore-screen .region{border:0}#explore-screen .region .cover{height:200px;border-radius:14px;overflow:hidden}
#explore-screen .region div:last-child{display:grid;grid-template-columns:1fr auto;gap:0;padding:10px 0}
#explore-screen .region small{grid-column:1}
#explore-screen .region div:last-child:after{content:'View more';grid-column:2;grid-row:1/span 2;align-self:start;margin:0;border-radius:5px;padding:7px 10px}
.bottom{left:50%;right:auto;transform:translateX(-50%);width:min(96%,464px);bottom:max(8px,env(safe-area-inset-bottom));border:1px solid #d6dae5;border-radius:15px;box-shadow:0 3px 8px #202e5c20;padding:4px;gap:0}
.bottom a{color:#929cb6;min-height:48px;font-size:11px}.bottom a[aria-current=page]{color:#202e5c;background:white}
.bottom svg{width:23px;height:23px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.destination h1{font-weight:550;font-size:29px;letter-spacing:-.02em}
.destination h2{color:#151515;font-weight:550;font-size:22px}
.dest-activities{gap:9px}.dest-tile{background:transparent;min-height:88px;padding:0;color:#151515;align-content:start}
.dest-tile:first-child{background:transparent}.dest-tile span{display:grid;place-items:center;background:#d6dbe7;border-radius:14px;height:58px;font-size:27px}
.dest-tile:first-child span{background:#ffdb65}.dest-tile strong{font-weight:500}
.destination .dest-tile:disabled:after{content:none}
.dest-services{gap:12px}.destination .service-tile{min-height:135px;color:#202e5c;background:#e5dced;display:flex;flex-direction:column;justify-content:end;align-items:center;font-weight:600}
.destination .service-tile:nth-child(2){background:#202e5c;color:white}
.destination .dest-start{background:#202e5c;color:#fff}
#tracks-screen{position:relative;min-height:70dvh;border-radius:20px;overflow:hidden;background:linear-gradient(160deg,#24577a,#dce5ec);color:white;padding:16px;display:flex;flex-direction:column;gap:12px}
#trackPhoto{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:0}
#tracks-screen:after{content:'';position:absolute;inset:0;background:linear-gradient(180deg,#0d254c60,transparent 35%,#dce5ecee 78%);pointer-events:none}
#tracks-screen>*:not(img){position:relative;z-index:1}
#trackTitle{font-size:26px;color:#202e5c;text-align:center;margin-top:auto}
#trackDetails{display:grid;grid-template-columns:1fr 1fr;background:white;color:#202e5c;border-radius:14px;padding:15px;gap:10px}
#trackDetails strong{display:block;font-size:19px}
#trackStart,#trackMap{background:#202e5c;color:white;width:100%}
#trackCaption{font-size:12px;color:#202e5c;background:#ffffffe0;padding:8px;border-radius:8px}
@media(min-width:700px){body{border-radius:26px;margin:18px auto;min-height:calc(100dvh - 36px);box-shadow:0 12px 40px #202e5c15}}
'''
TRACK=r'''<section id="tracks-screen" data-node-id="16:317" hidden><img id="trackPhoto" alt="" hidden><a class="backlink" href="#destination">← Tracks</a><h1 id="trackTitle"></h1><p id="trackCaption"></p><div id="trackDetails"><div>Height<strong id="trackHeight"></strong></div><div>Length<strong>Not calculated</strong></div></div><a id="trackMap" class="btn" href="/maps">Detailed map</a><a id="trackStart" class="btn" href="/maps">▶ Start</a></section>'''
JS=r'''
// Final reference tracks screen: real data only.
function showTracks(f,url){
 const p=f.properties;by('trackTitle').textContent=p.name;
 by('trackHeight').textContent=p.ele?String(p.ele)+' m (OSM)':'Unknown';
 const photo=by('trackPhoto');photo.hidden=true;photo.alt='';
 by('trackCaption').textContent='Mapped destination. Route length and path appear after calculation. No verified trail or summit photo.';
 by('trackMap').href=url;by('trackStart').href=url+'&intent=plan&activity=hiking';
 by('trackStart').hidden=p.position_type==='geometry_reference';
 location.hash='tracks';selectScreen();
}
const navPaths=['M3 10 L12 3 L21 10 V21 H15 V14 H9 V21 H3 Z','M10 3 A7 7 0 1 0 10 17 A7 7 0 1 0 10 3 M15 15 L21 21','M12 2 A10 10 0 1 0 12 22 A10 10 0 1 0 12 2 M16 8 L14 14 L8 16 L10 10 Z','M3 6 H21 V21 H3 Z M3 10 H21 M7 3 V7 M17 3 V7','M12 3 A4 4 0 1 0 12 11 A4 4 0 1 0 12 3 M4 21 V18 Q4 13 12 13 Q20 13 20 18 V21 Z'];
document.querySelectorAll('.bottom span').forEach((span,i)=>{const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');svg.setAttribute('viewBox','0 0 24 24');path.setAttribute('d',navPaths[i]);svg.append(path);span.replaceChildren(svg)});
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    p=ROOT/"outdoor.html"
    if p.is_symlink():raise SystemExit("Unsafe source")
    old=p.read_text()
    if "FINAL DESIGN: original four-screen reference" in old:print("FINAL DESIGN ALREADY INSTALLED");return
    def rep(s,a,b):
        if s.count(a)!=1:raise ValueError("Unexpected anchor: "+a)
        return s.replace(a,b,1)
    s=rep(old,"</style>",CSS+"</style>")
    s=rep(s,'<section id="tools-screen" hidden>',TRACK+'<section id="tools-screen" hidden>')
    s=rep(s,"tracks.href=mapURL;tracks.className","tracks.href='#tracks';tracks.onclick=e=>{e.preventDefault();showTracks(f,mapURL)};tracks.className")
    s=rep(s,"location.hash==='#destination'&&selectedDestination?'destination':'home'","location.hash==='#tracks'&&selectedDestination?'tracks':location.hash==='#destination'&&selectedDestination?'destination':'home'")
    s=rep(s,"['home','explore','tools','destination']","['home','explore','tools','destination','tracks']")
    s=rep(s,"</script>",JS+"</script>")
    s=rep(s,'<option value="camping">Camping</option>','<option value="camp_site">Camping</option><option value="spring">Water sources</option><option value="parking">Parking</option><option value="toilets">Toilets</option><option value="hospital">Hospitals</option>')
    s=rep(s,"panel.append(start,mk('p'","if(p.position_type==='geometry_reference'){start.hidden=true;activities.firstChild.removeAttribute('href');}panel.append(start,mk('p'")
    backup=Path.home()/"kurdway-backups"/("FINAL-DESIGN-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"));backup.mkdir(parents=True,mode=0o700);shutil.copy2(p,backup/p.name)
    try:
        p.write_text(s)
        js=backup/"check.js";js.write_text(s.split("<script>",1)[1].split("</script>",1)[0])
        subprocess.run(["node","--check",str(js)],check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        p.write_text(old);raise
    print("FINAL DESIGN BUILD PASS — reference layout phase; browser and photo assets require verification")
if __name__=="__main__":main()
