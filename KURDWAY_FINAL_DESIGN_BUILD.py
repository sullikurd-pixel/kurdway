#!/usr/bin/env python3
"""Reference-inspired mobile layout; preserves live search, routing and tools."""
from pathlib import Path
import subprocess,sys,shutil,json
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
ASSETS=json.loads("{\"hero-mask\":\"8841a.svg\",\"hero-landscape\":\"714be.svg\",\"hero-hiker\":\"ae0f8.svg\",\"arrow\":\"113e6.svg\",\"menu\":\"1ddc8.svg\",\"equipment\":\"58257.png\",\"instructors\":\"fe2cd.png\",\"tracks\":\"387ad.png\",\"hike\":\"c8a97.png\",\"stay\":\"a1e1a.png\",\"food\":\"0a667.png\",\"games\":\"07fc9.png\",\"map-marker\":\"1f5de.png\",\"heart\":\"1d78e.png\",\"back-circle\":\"0eb8a.svg\",\"back-arrow\":\"178aa.svg\",\"home-nav\":\"7858c.svg\",\"explore-nav\":\"46702.svg\",\"bell\":\"df6eb.svg\"}")
CSS=r'''
/* FINAL DESIGN: original four-screen reference */
/* Figma assets served locally; regional photographs are not template photos. */
:root{--g:#202e5c;--gold:#ffdb65;--muted:#64748b;font-family:Poppins,system-ui,sans-serif;background:#ebffbd}
body{max-width:430px;margin:auto;background:#fff;min-height:100dvh;padding-bottom:85px}
header,main{max-width:430px;padding:14px 16px}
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
.bottom{left:50%;right:auto;transform:translateX(-50%);width:min(96%,414px);bottom:max(8px,env(safe-area-inset-bottom));border:1px solid #d6dae5;border-radius:15px;box-shadow:0 3px 8px #202e5c20;padding:4px;gap:0}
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

:root{--gold:#ffde6a;background:#edffba}.hero{grid-template-columns:52% 48%;gap:0;min-height:230px}.hero h1{font-size:17px;line-height:1.69;font-weight:600}.hero p{display:none}.hero .kw-art{position:relative;grid-column:2;grid-row:1;height:224px;width:100%;background:none}.hero .kw-art img{position:absolute;height:auto;max-width:100%;border-radius:0}.hero .kw-art .landscape{width:96%;height:100%;object-fit:contain;mask:url('/figma-ui/hero-mask.svg') center/contain no-repeat;-webkit-mask:url('/figma-ui/hero-mask.svg') center/contain no-repeat}.hero .kw-art .hiker{left:4%;top:32%;width:23%}.hero .btn img{width:25px;height:25px;position:static;border-radius:0}.kw-menu img{width:27px;height:auto}.kw-menu{min-height:44px;min-width:44px;display:grid;place-items:center}.kw-gallery-footer{display:flex;align-items:center;gap:8px;border-bottom:1px solid #bbb;padding:12px 0}.kw-gallery-footer img{width:27px;height:27px;object-fit:contain}.kw-gallery-footer .btn{margin-left:auto;min-height:34px;border-radius:5px;font-size:12px}.kw-discover{display:flex;gap:10px;align-items:center;margin:15px 0}.kw-discover img{width:50px;height:50px;object-fit:contain;border-radius:50%}.kw-discover small{display:block;color:#739088;font-size:12px}.home-gallery{grid-template-columns:167fr 176fr;grid-template-rows:95px 95px}.dest-tile span{width:67px;max-width:100%;height:67px;margin:auto}.dest-tile span img{width:35px;height:35px;object-fit:contain}.dest-activities{gap:9px}.dest-tile strong{font-size:14px}.destination .dest-start{background:#ffde6a;color:#202e5c}.dest-services{grid-template-rows:133px 48px 131px;gap:10px 16px}.destination .service-tile{position:relative;overflow:hidden;min-height:0;padding:8px;border-radius:18px;justify-content:end}.service-tile img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.service-tile span{position:relative;color:white;background:#202e5c;padding:3px 8px;border-radius:8px;font-size:13px}.service-tile.kw-equipment{grid-column:1;grid-row:1;background:#f6eadf}.service-tile.kw-tracks{grid-column:2;grid-row:1/3;background:#e0d8ef}.service-tile.kw-safety{grid-column:1;grid-row:2/4;background:#cde7fa}.service-tile.kw-weather{grid-column:2;grid-row:3;justify-content:center;background:#202e5c;color:white}.kw-back-icon{display:inline-grid;place-items:center;width:31px;height:31px;background:url('/figma-ui/back-circle.svg') center/contain no-repeat;margin-right:8px}.kw-back-icon img{width:12px;transform:rotate(180deg)}#tracks-screen .backlink{font-size:24px;color:white}#trackPhoto{z-index:0}.kw-track-actions{display:flex;gap:8px}.kw-track-actions a{flex:1}.bottom a{position:relative}.bottom .kw-nav-art{position:absolute;inset:0;width:100%;height:100%;object-fit:fill;pointer-events:none}.bottom a span{position:relative}.bottom.kw-original-nav a{color:transparent!important;background:transparent!important;z-index:1}.bottom.kw-original-nav a:focus-visible{outline:2px solid #202e5c}.bottom.kw-original-nav a span{visibility:hidden}.bottom.kw-original-nav{min-height:52px;padding:0;border:0;overflow:hidden}.kw-unavailable{font-size:11px;color:#64748b}#explore-screen .head:first-child{margin:0 0 18px}.kw-search-first{margin-bottom:20px}.kw-search-first .fields{display:grid;grid-template-columns:1fr 1fr}.kw-search-first #query{grid-column:1/-1}.kw-search-first .result{min-height:48px}.kw-viewmore{font-weight:400}.destination h1{overflow-wrap:anywhere}.destination .stats{margin:12px 0}.kw-menu-links{display:grid;gap:8px}.kw-menu-links a{min-height:44px;display:flex;align-items:center}.hero .kw-art .hiker{z-index:1}

'''
TRACK=r'''<section id="tracks-screen" data-node-id="16:317" hidden><img id="trackPhoto" alt="" hidden><a class="backlink" href="#destination">← Tracks</a><h1 id="trackTitle"></h1><p id="trackCaption"></p><div id="trackDetails"><div>Height<strong id="trackHeight"></strong></div><div>Length<strong>Not calculated</strong></div></div><a id="trackMap" class="btn" href="/maps">Detailed map</a><a id="trackStart" class="btn" href="/maps">▶ Start</a></section>'''
JS=r'''
// Final reference tracks screen: real data only.
function showTracks(f,url){
 const p=f.properties;by('trackTitle').textContent=p.name;
 by('trackHeight').textContent=p.ele?String(p.ele)+' m (OSM)':'Unknown';
 const photo=by('trackPhoto');photo.hidden=true;photo.alt='Regional landscape, not a verified summit photograph';photo.onload=()=>photo.hidden=false;photo.onerror=()=>photo.hidden=true;if(['iq','ir','sy'].includes(p.region))photo.src='/outdoor-photo/'+p.region;else photo.removeAttribute('src');
 by('trackCaption').textContent='Mapped destination. Route length and path appear after calculation. Regional landscape for context only; no verified trail or summit photograph.';
 by('trackMap').href=url;by('trackStart').href=url+'&intent=plan&activity=hiking';
 by('trackStart').hidden=p.position_type==='geometry_reference';
 location.hash='tracks';selectScreen();
}
const nav=document.querySelector('.bottom'),art=mk('img');art.className='kw-nav-art';art.alt='';nav.prepend(art);function updateNavArt(){const explore=location.hash==='#explore';art.src='/figma-ui/'+(explore?'explore-nav':'home-nav')+'.svg';nav.classList.toggle('kw-original-nav',location.hash===''||location.hash==='#home'||explore)}art.onerror=()=>nav.classList.remove('kw-original-nav');window.addEventListener('hashchange',updateNavArt);updateNavArt();
const searchPanel=by('query').closest('.panel');searchPanel.classList.add('kw-search-first');by('regions').before(searchPanel);const oldExplore=by('explore');if(oldExplore)oldExplore.hidden=true;

'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    p=ROOT/"outdoor.html"
    server=ROOT/"server.py";preview=ROOT/"platform_preview.py";test=ROOT/"test_final_design.py"
    folder=ROOT/"design-assets"/"figma-ui"
    old_server=server.read_text();old_preview=preview.read_text()
    if any(x.is_symlink() for x in (server,preview,test,folder)):raise SystemExit("Unsafe paths")
    if p.is_symlink():raise SystemExit("Unsafe source")
    old=p.read_text()
    if "Figma assets served locally; regional photographs are not template photos." in old:
        if not folder.is_dir() or not test.is_file():raise SystemExit("Incomplete Figma install; preserve files for review")
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        print("FIGMA DESIGN ALREADY INSTALLED AND TESTED");return
    original=old
    if "FINAL DESIGN: original four-screen reference" in old:
        # Recover only the known earlier installer output, never discard other edits.
        import importlib.util
        legacy=ROOT/"KURDWAY_LEGACY_DESIGN_CHECK.py"
        if legacy.exists():raise SystemExit("Legacy check file already exists")
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            lp=Path(td)/"legacy.py"
            lp.write_bytes(subprocess.check_output(["git","show","dd3abf4^:KURDWAY_FINAL_DESIGN_BUILD.py"],cwd=ROOT))
            spec=importlib.util.spec_from_file_location("legacy_design",lp)
            m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
            base=subprocess.check_output(["git","show","HEAD:outdoor.html"],cwd=ROOT,text=True)
            expected=base.replace("</style>",m.CSS+"</style>",1)
            expected=expected.replace('<section id="tools-screen" hidden>',m.TRACK+'<section id="tools-screen" hidden>',1)
            expected=expected.replace("tracks.href=mapURL;tracks.className","tracks.href='#tracks';tracks.onclick=e=>{e.preventDefault();showTracks(f,mapURL)};tracks.className",1)
            expected=expected.replace("location.hash==='#destination'&&selectedDestination?'destination':'home'","location.hash==='#tracks'&&selectedDestination?'tracks':location.hash==='#destination'&&selectedDestination?'destination':'home'",1)
            expected=expected.replace("['home','explore','tools','destination']","['home','explore','tools','destination','tracks']",1)
            expected=expected.replace("</script>",m.JS+"</script>",1)
            expected=expected.replace('<option value="camping">Camping</option>','<option value="camp_site">Camping</option><option value="spring">Water sources</option><option value="parking">Parking</option><option value="toilets">Toilets</option><option value="hospital">Hospitals</option>',1)
            expected=expected.replace("panel.append(start,mk('p'","if(p.position_type==='geometry_reference'){start.hidden=true;activities.firstChild.removeAttribute('href');}panel.append(start,mk('p'",1)
            if old!=expected:raise SystemExit("Local design differs from known legacy output; no files changed")
            old=base
        print("Verified legacy layout; upgrading without discarding other edits")
    def rep(s,a,b):
        if s.count(a)!=1:raise ValueError("Unexpected anchor: "+a)
        return s.replace(a,b,1)
    s=rep(old,"</style>",CSS+"</style>")
    s=rep(s,'<a href="/account">Profile</a></header>','<a class="kw-menu" href="#tools" aria-label="Menu"><img src="/figma-ui/menu.svg" alt=""></a></header>')
    s=rep(s,'<img src="/outdoor-photo/ir" alt="Hewraman landscape" onerror="this.hidden=true">','<div class="kw-art" aria-hidden="true"><img class="landscape" src="/figma-ui/hero-landscape.svg" alt=""><img class="hiker" src="/figma-ui/hero-hiker.svg" alt=""></div>')
    s=rep(s,'Explore now →</a>','Explore Now <img src="/figma-ui/arrow.svg" alt=""></a>')
    s=rep(s,'<div class="home-gallery" id="home-gallery"></div>','<div class="kw-discover"><img src="/brand-logo" alt=""><div>Discover Kurdistan<small>Explore mapped landscapes and real regional photographs.</small></div></div><div class="home-gallery" id="home-gallery"></div><div class="kw-gallery-footer"><img src="/figma-ui/heart.png" alt=""><span>Discover more</span><a class="btn" href="#explore">View more</a></div>')
    s=rep(s,'<div class="head"><h2>Explore regions</h2><a href="/maps">Map →</a></div>','<div class="head"><a class="backlink" href="#home"><span class="kw-back-icon"><img src="/figma-ui/back-arrow.svg" alt=""></span>Explore Now</a><a href="/maps">Map →</a></div>')
    s=rep(s,"for(const [symbol,label,href] of [['↗','Hike',mapURL],['⌂','Stay',null],['♧','Food',null],['△','Camping',null]])","for(const [symbol,label,href] of [['hike','Hike',mapURL+'&intent=plan&activity=hiking'],['stay','Stay',null],['food','Food',null],['games','Games',null]])")
    s=rep(s,"tile.append(mk('span',symbol),mk('strong',label));","const icon=mk('span'),im=mk('img');im.alt='';im.src='/figma-ui/'+symbol+'.png';icon.append(im);tile.append(icon,mk('strong',label));")
    s=rep(s,"services.append(tracks,weather);","const eq=mk('a');eq.href='#tools';eq.className='service-tile kw-equipment';const safety=mk('a');safety.href='/maps';safety.className='service-tile kw-safety';tracks.classList.add('kw-tracks');weather.classList.add('kw-weather');for(const [tile,img,label] of [[eq,'equipment','Trip tools'],[tracks,'tracks','Tracks'],[safety,'instructors','Map & safety']]){const art=mk('img');art.alt='';art.src='/figma-ui/'+img+'.png';tile.replaceChildren(art,mk('span',label))}services.append(eq,tracks,safety,weather);")
    s=rep(s,'<a class="panel" href="/maps"><strong>Offline & safety</strong>','<a class="panel" href="/offline-routes"><strong>Offline routes</strong>')
    s=rep(s,'<a href="/maps"><span aria-hidden="true">◎</span>Tracks</a>','<a href="/maps" id="kwTracksNav"><span aria-hidden="true">◎</span>Tracks</a>')
    s=rep(s,'<section id="tools-screen" hidden>',TRACK+'<section id="tools-screen" hidden>')
    s=rep(s,"tracks.href=mapURL;tracks.className","tracks.href='#tracks';tracks.onclick=e=>{e.preventDefault();showTracks(f,mapURL)};tracks.className")
    s=rep(s,"location.hash==='#destination'&&selectedDestination?'destination':'home'","location.hash==='#tracks'&&selectedDestination?'tracks':location.hash==='#destination'&&selectedDestination?'destination':'home'")
    s=rep(s,"['home','explore','tools','destination']","['home','explore','tools','destination','tracks']")
    s=rep(s,"</script>",JS+"</script>")
    s=rep(s,'<option value="camping">Camping</option>','<option value="camp_site">Camping</option><option value="spring">Water sources</option><option value="parking">Parking</option><option value="toilets">Toilets</option><option value="hospital">Hospitals</option>')
    s=rep(s,"panel.append(start,mk('p'","if(p.position_type==='geometry_reference'){start.hidden=true;activities.firstChild.removeAttribute('href');}panel.append(start,mk('p'")
    s=s.replace("location.hash='destination';selectScreen();}","by('kwTracksNav').onclick=e=>{e.preventDefault();showTracks(f,mapURL)};location.hash='destination';selectScreen();}",1)
    names=sorted(k+"."+v.rsplit(".",1)[1] for k,v in ASSETS.items())
    route='''@app.get("/figma-ui/{name}")
def figma_ui(name: str):
    if name not in '''+repr(names)+''':raise HTTPException(404)
    path=ROOT/"design-assets"/"figma-ui"/name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise HTTPException(404)
    return FileResponse(path,headers={"X-Content-Type-Options":"nosniff","Content-Security-Policy":"default-src 'none'; sandbox","Cache-Control":"no-cache"})

'''
    new_server=rep(old_server,'@app.get("/{name}")',route+'@app.get("/{name}")')
    new_preview=rep(old_preview,"PUBLIC=frozenset({","PUBLIC=frozenset({"+",".join(repr("/figma-ui/"+n) for n in names)+",")
    if folder.exists() or test.exists():raise SystemExit("Existing final design files require review")
    if len(sys.argv)!=3 or sys.argv[1]!="build":raise SystemExit("Usage: python KURDWAY_FINAL_DESIGN_BUILD.py build <Figma asset prefix>")
    prefix=sys.argv[2].rstrip("/")
    if not __import__("re").fullmatch(r"https://www\.figma\.com/api/mcp/asset/[0-9a-f-]{36}",prefix):raise SystemExit("Invalid Figma asset prefix")
    backup=Path.home()/"kurdway-backups"/("FINAL-DESIGN-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"));backup.mkdir(parents=True,mode=0o700);shutil.copy2(p,backup/p.name)
    shutil.copy2(server,backup/server.name);shutil.copy2(preview,backup/preview.name)
    folder.mkdir(parents=True)
    try:
        for key,src in ASSETS.items():
            dest=folder/(key+"."+src.rsplit(".",1)[1])
            subprocess.run(["curl","-fL","--retry","2","--max-time","60",prefix+"/"+src,"-o",str(dest)],check=True)
            data=dest.read_bytes()
            if not 0<len(data)<=10000000:raise ValueError("Invalid asset size")
            if dest.suffix==".png":
                # Figma may deliver JPEG or WebP content even for a PNG-named asset.
                from PIL import Image
                from io import BytesIO
                with Image.open(BytesIO(data)) as im:
                    if im.format not in ("PNG","JPEG","WEBP"):raise ValueError("Unsupported raster format "+key+": "+str(im.format))
                    if im.width*im.height>16000000:raise ValueError("Oversized image "+key)
                    fmt=im.format
                    im.verify()
                with Image.open(BytesIO(data)) as im:
                    im.load()
                    im.convert("RGBA").save(dest,format="PNG")
                print("Verified raster:",key,fmt,"-> PNG")
            elif b"<svg" not in data[:2000] or b"<script" in data.lower() or b"<!doctype html" in data.lower():raise ValueError("Invalid SVG "+key)
        p.write_text(s);server.write_text(new_server);preview.write_text(new_preview)
        test.write_text("""from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed
def test_final_design():
    h=Path(__file__).with_name("outdoor.html").read_text()
    for x in ('data-node-id="16:2"','data-node-id="16:193"','data-node-id="6:2"','data-node-id="16:317"','geometry_reference','intent=plan&activity=hiking','/figma-ui/hero-landscape.svg'):
        assert x in h
    assert "api/mcp/asset" not in h
    assert preview_allowed("GET","/figma-ui/hike.png")
    assert not preview_allowed("POST","/figma-ui/hike.png")
    c=TestClient(app,base_url="http://localhost")
    assert c.get("/figma-ui/hike.png").status_code==200
    assert c.get("/figma-ui/missing.png").status_code==404
""")
        js=backup/"check.js";js.write_text(s.split("<script>",1)[1].split("</script>",1)[0])
        subprocess.run(["node","--check",str(js)],check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        p.write_text(original);server.write_text(old_server);preview.write_text(old_preview);test.unlink(missing_ok=True);shutil.rmtree(folder);raise
    print("FINAL DESIGN BUILD PASS — local Figma assets installed; browser verification required")
if __name__=="__main__":main()
