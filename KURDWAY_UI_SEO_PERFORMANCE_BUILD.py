#!/usr/bin/env python3
"""KURDWAY final UI / SEO / performance preview build.
Downloads only two explicitly credited Commons originals, creates local optimized
derivatives, keeps preview non-indexable, validates and rolls back on failure.
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import quote
from io import BytesIO
from PIL import Image, ImageOps
ROOT=Path(__file__).resolve().parent
PHOTOS={
"qendil":("qendil-3-w900-h900.jpeg","KURDSHOP"),
"bakur":("Hakkâri Cilo Dağları.jpg","Candanozgenkrusa")
}
def sha(b):return hashlib.sha256(b).hexdigest()
def download(url,p):
    subprocess.run(["curl","--fail","--location","--proto","=https","--proto-redir","=https","--max-time","90","--max-filesize","25000000","--retry","1","--user-agent","KURDWAY-development/1.0 (Wikimedia photo attribution in app)","--output",str(p),url],check=True)
    if not 0<p.stat().st_size<=25_000_000:raise ValueError("Invalid download size")
    return p.read_bytes()
def encode(data,width,fmt):
    with Image.open(BytesIO(data)) as im:
        if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>45_000_000:raise ValueError("Unexpected photograph format")
        im=ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((width,width),Image.Resampling.LANCZOS)
        out=BytesIO();im.save(out,fmt,quality=78 if fmt=="WEBP" else 85,method=6 if fmt=="WEBP" else 0)
        return out.getvalue()
def rep(s,a,b):
    if s.count(a)!=1:raise ValueError("Unexpected anchor: "+a[:100])
    return s.replace(a,b,1)
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    h=ROOT/"outdoor.html";p=ROOT/"server.py";v=ROOT/"platform_preview.py";t=ROOT/"test_final_design.py";newtest=ROOT/"test_ui_performance.py"
    html=h.read_text();server=p.read_text();preview=v.read_text();tests=t.read_text()
    if "KURDWAY PERFORMANCE V1" in html:
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        print("PERFORMANCE BUILD ALREADY INSTALLED");return
    if "KURDWAY BRANDING AND PHOTO BUILD" not in html:raise SystemExit("Install branding first")
    if newtest.exists():raise SystemExit("Existing test file; review first")
    photo_dir=ROOT/"design-assets"/"kurdistan-photos"
    paths={}
    manifest=[]
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"photo"
        for key,(title,author) in PHOTOS.items():
            name=title.replace(" ","_");digest=hashlib.md5(name.encode()).hexdigest()
            url="https://upload.wikimedia.org/wikipedia/commons/"+digest[0]+"/"+digest[:2]+"/"+quote(name)
            if key=="qendil":url="https://kurdshop.net/content/upload/1/root/"+name
            data=download(url,tmp)
            source="https://kurdshop.net/en/geography/1725" if key=="qendil" else "https://commons.wikimedia.org/wiki/File:"+quote(name)
            record={"name":key,"title":title,"author":author,"source":source,"license":"CC BY-SA 4.0","license_url":"https://creativecommons.org/licenses/by-sa/4.0/","original_sha256":sha(data),"modification":"Resized and compressed; display crop","files":{}}
            for width in (480,960):
                filename=f"{key}-{width}.webp";b=encode(data,width,"WEBP")
                paths[photo_dir/filename]=b;record["files"][filename]=sha(b)
            if key=="bakur":
                b=encode(data,960,"JPEG");paths[photo_dir/"bakur.jpg"]=b;record["files"]["bakur.jpg"]=sha(b)
            if key=="qendil":record.update(license="Permission reported by project owner",license_url=None,original_url=url)
            manifest.append(record)
        for key in ("basur","rojhilat","rojava"):
            f=photo_dir/(key+".jpg")
            if not f.is_file() or f.is_symlink():raise ValueError("Missing approved regional photo "+key)
            for width in (480,960):paths[photo_dir/f"{key}-{width}.webp"]=encode(f.read_bytes(),width,"WEBP")
    paths[photo_dir/"performance-credits.json"]=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
    html=rep(html,"<title>KURDWAY Hiking · Design Build 1</title>",'''<title>KURDWAY | Hiking, Mountains & Trails of Kurdistan</title>
<meta name="description" content="Explore Kurdistan's mountains, nature and mapped destinations across Başûr, Rojhilat, Bakur and Rojava. Plan outdoor adventures with KURDWAY.">
<meta name="robots" content="noindex,nofollow">
<meta property="og:type" content="website">
<meta property="og:title" content="KURDWAY | Explore Kurdistan">
<meta property="og:description" content="Discover mountains, nature and mapped destinations across Kurdistan.">
<meta property="og:image" content="/outdoor-image/qendil-960.webp">
<link rel="icon" type="image/jpeg" href="/brand-logo">
<link rel="preload" as="image" href="/outdoor-image/qendil-480.webp" imagesrcset="/outdoor-image/qendil-480.webp 480w, /outdoor-image/qendil-960.webp 960w" imagesizes="(min-width:850px) 360px, 45vw">''')
    html=rep(html,'<div class="kw-art" aria-hidden="true"><img class="landscape" src="/figma-ui/hero-landscape.svg" alt=""><img class="hiker" src="/figma-ui/hero-hiker.svg" alt=""></div>','''<div class="kw-art kw-qendil"><img src="/outdoor-image/qendil-480.webp" srcset="/outdoor-image/qendil-480.webp 480w, /outdoor-image/qendil-960.webp 960w" sizes="(min-width:850px) 360px, 45vw" width="480" height="320" fetchpriority="high" decoding="async" alt="Qendil mountains, Kurdistan"><small>Qendil · KURDSHOP</small></div>''')
    html=rep(html,"im.src='/outdoor-photo/'+id;cover.append(im)","const file={iq:'basur',ir:'rojhilat',tr:'bakur',sy:'rojava'}[id];im.src='/outdoor-image/'+file+'-480.webp';im.srcset='/outdoor-image/'+file+'-480.webp 480w, /outdoor-image/'+file+'-960.webp 960w';im.sizes='(min-width:850px) 360px, 45vw';im.width=480;im.height=320;im.decoding='async';cover.append(im)")
    html=rep(html,"<summary>Photo credits & map sources</summary>","""<summary>Photo credits & map sources</summary><p><a href="https://kurdshop.net/en/geography/1725">Qendil — KURDSHOP (used with permission reported by project owner)</a> · <a href="https://commons.wikimedia.org/wiki/File:Hakk%C3%A2ri_Cilo_Da%C4%9Flar%C4%B1.jpg">Cilo — Candanozgenkrusa</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. CC BY-SA applies to the Cilo image only in this credit. Images resized and compressed, cropped for display.</p>""")
    html=rep(html,"</style>",'''
/* KURDWAY PERFORMANCE V1 */
.hero .kw-qendil{width:100%;max-width:none;height:220px;position:relative;overflow:hidden;border-radius:20px}
.hero .kw-qendil img{position:absolute;inset:0;width:100%;height:100%;max-width:none;object-fit:cover;border-radius:20px}
.hero .kw-qendil small{position:absolute;bottom:0;left:0;right:0;color:white;background:#202e5cdd;padding:6px;font-size:10px}
.hero{gap:12px;grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
.hero .btn{min-height:44px}
.home-gallery .cover img{width:100%;height:100%;object-fit:cover}
:focus-visible{outline:2px solid #202e5c;outline-offset:3px}
[hidden]{display:none!important}
@media(min-width:850px){.hero .kw-qendil{height:250px;max-width:360px}.hero h1{font-size:26px}}
@media(max-width:350px){.hero .kw-qendil{height:180px}}
</style>''')
    allowed=[f"{n}-{w}.webp" for n in ("qendil","bakur","basur","rojhilat","rojava") for w in (480,960)]
    route='''@app.get("/outdoor-image/{name}")
def outdoor_image(name: str):
    if name not in '''+repr(allowed)+''':raise HTTPException(404)
    path=ROOT/"design-assets"/"kurdistan-photos"/name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):raise HTTPException(404)
    return FileResponse(path,media_type="image/webp",headers={"Cache-Control":"public, max-age=86400","X-Content-Type-Options":"nosniff","X-Robots-Tag":"noindex"})

@app.get("/robots.txt")
def robots():
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse("User-agent: *\\nDisallow: /\\n",headers={"Cache-Control":"no-store"})

'''
    server=rep(server,'@app.get("/{name}")',route+'@app.get("/{name}")')
    preview=rep(preview,"PUBLIC=frozenset({","PUBLIC=frozenset({"+",".join(repr("/outdoor-image/"+n) for n in allowed)+",'/robots.txt',")
    # Keep preview pages and responses out of search indexes, not a substitute for private access.
    preview=rep(preview,"        await self.app(scope,receive,send)",'''        async def preview_send(message):
            if message["type"]=="http.response.start":
                message=dict(message)
                message["headers"]=[(k,v) for k,v in message.get("headers",[]) if k.lower()!=b"x-robots-tag"]+[(b"x-robots-tag",b"noindex, nofollow")]
            await send(message)
        await self.app(scope,receive,preview_send)''')
    tests=rep(tests,"'/figma-ui/hero-landscape.svg'","'/outdoor-image/qendil-480.webp'")
    paths.update({h:html.encode(),p:server.encode(),v:preview.encode(),t:tests.encode()})
    paths[newtest]=b'''from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed,ReadOnlyPreview
def test_performance_assets():
    c=TestClient(app,base_url="http://localhost")
    h=c.get("/").text
    assert 'name="robots" content="noindex,nofollow"' in h
    assert 'fetchpriority="high"' in h and "Qendil mountains, Kurdistan" in h
    assert "Disallow: /" in c.get("/robots.txt").text
    for name in ("qendil","bakur","basur","rojhilat","rojava"):
        for size in (480,960):
            url=f"/outdoor-image/{name}-{size}.webp"
            assert preview_allowed("GET",url) and not preview_allowed("POST",url)
            r=c.get(url)
            assert r.status_code==200 and r.headers["content-type"]=="image/webp"
            assert r.content[:4]==b"RIFF" and r.content[8:12]==b"WEBP"
    assert c.get("/outdoor-image/unknown.webp").status_code==404
    assert c.get("/outdoor-photo/tr").status_code==200
    pc=TestClient(ReadOnlyPreview(app),base_url="http://localhost")
    assert pc.get("/").headers["x-robots-tag"]=="noindex, nofollow"
'''
    backup=Path.home()/"kurdway-backups"/("PERFORMANCE-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    old={}
    for f in paths:
        if f.is_symlink() or not f.resolve().is_relative_to(ROOT):raise ValueError("Unsafe target")
        old[f]=f.read_bytes() if f.exists() else None
        if old[f] is not None:
            b=backup/f.relative_to(ROOT);b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(old[f])
    try:
        for f,b in paths.items():f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
        for i,s in enumerate(re.findall(r"<script>(.*?)</script>",html,re.S)):
            f=backup/f"check-{i}.js";f.write_text(s);subprocess.run(["node","--check",str(f)],check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for f,b in old.items():
            if b is None:f.unlink(missing_ok=True)
            else:f.write_bytes(b)
        raise
    print("UI SEO PERFORMANCE BUILD PASS")
    print("Local optimized WebP assets:",sum(len(b) for f,b in paths.items() if f.suffix==".webp"),"bytes")
    print("Preview remains private and noindex. Lighthouse measurements and font verification still required.")
if __name__=="__main__":main()
