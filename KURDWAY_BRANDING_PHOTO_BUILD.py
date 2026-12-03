#!/usr/bin/env python3
"""KURDWAY branding and approved regional photography.
Run export on Mac, upload the zip privately, then install on Codespaces.
Photos are never relabeled or generated. Bakur may be supplied separately with credits.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
REGIONS={"iq":"basur.jpg","ir":"rojhilat.jpg","tr":"bakur.jpg","sy":"rojava.jpg"}
LOGOS={"kurdway-en.jpg":"6c4a2db44cd9b6b8e46cbc6c52dbadbc8ab452cb58dad3c1abf22ec00b7223ff","kurdway-ckb.jpg":"1a285b1757b1331b16c3f6f859eaf9cc402a07f1da360cc575c6acd801a40881"}
CREDITS={
"iq":{"title":"Kharand Valley between Rawanduz and Soran 2.jpg","author":"Leviclancy","license":"CC BY-SA 4.0","source":"https://commons.wikimedia.org/wiki/File:Kharand_Valley_between_Rawanduz_and_Soran_2.jpg","license_url":"https://creativecommons.org/licenses/by-sa/4.0/"},
"ir":{"title":"A typical landscape of the Hawraman region, Kurdistan.jpg","author":"Adnan Moradi","license":"CC BY-SA 4.0","source":"https://commons.wikimedia.org/wiki/File:A_typical_landscape_of_the_Hawraman_region,_Kurdistan.jpg","license_url":"https://creativecommons.org/licenses/by-sa/4.0/"},
"sy":{"title":"تلال جبل حلب.JPG","author":"عمرو بن كلثوم","license":"CC BY-SA 3.0","source":"https://commons.wikimedia.org/wiki/File:تلال_جبل_حلب.JPG","license_url":"https://creativecommons.org/licenses/by-sa/3.0/"}
}
def sha(data):return hashlib.sha256(data).hexdigest()
def valid_jpeg(data):
    from PIL import Image
    from io import BytesIO
    if not 0<len(data)<=20_000_000:raise ValueError("Invalid image size")
    with Image.open(BytesIO(data)) as im:
        if im.format!="JPEG" or im.width*im.height>40_000_000:raise ValueError("Expected bounded JPEG")
        im.verify()
    return data
def export(path,photo_dir,brand_dir):
    records=[]
    with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for name,digest in LOGOS.items():
            f=brand_dir/name
            if not f.is_file() or f.is_symlink():raise ValueError("Original logo missing: "+str(f))
            data=valid_jpeg(f.read_bytes())
            if sha(data)!=digest:raise ValueError("Logo differs from original: "+name)
            z.writestr("branding/"+name,data)
        for reg,credit in CREDITS.items():
            name=REGIONS[reg];f=photo_dir/name
            if not f.is_file() or f.is_symlink():
                print("Missing approved photo:",reg);continue
            data=valid_jpeg(f.read_bytes())
            z.writestr("photos/"+name,data)
            records.append(dict(credit,region=reg,file=name,sha256=sha(data),ai_generated=False))
        z.writestr("manifest.json",json.dumps(records,ensure_ascii=False))
    print("PRIVATE ASSET EXPORT:",path)
    print("Bakur requires a separately approved photograph and source credit.")
def install(path):
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    data={}
    allowed={"manifest.json",*("branding/"+n for n in LOGOS),*("photos/"+n for n in REGIONS.values())}
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)>7 or len({i.filename for i in infos})!=len(infos) or any(i.filename not in allowed or i.file_size>20_000_000 for i in infos):raise ValueError("Invalid bundle")
        for i in infos:data[i.filename]=z.read(i)
    for name,digest in LOGOS.items():
        if sha(valid_jpeg(data["branding/"+name]))!=digest:raise ValueError("Original logo checksum mismatch")
    records=json.loads(data["manifest.json"])
    if not isinstance(records,list) or len(records)>4:raise ValueError("Invalid manifest")
    seen=set()
    for rec in records:
        reg=rec["region"]
        if reg in seen or reg not in CREDITS or rec["file"]!=REGIONS[reg] or rec["ai_generated"] is not False:raise ValueError("Unapproved photo")
        if any(rec[k]!=v for k,v in CREDITS[reg].items()):raise ValueError("Credit mismatch")
        if sha(valid_jpeg(data["photos/"+rec["file"]]))!=rec["sha256"]:raise ValueError("Photo checksum mismatch")
        seen.add(reg)
    if {k for k in data if k.startswith("photos/")}!={"photos/"+r["file"] for r in records}:raise ValueError("Unexpected photo")
    paths={ROOT/"design-assets"/"kurdistan-photos"/r["file"]:data["photos/"+r["file"]] for r in records}
    paths[ROOT/"design-assets"/"kurdistan-photos"/"approved-manifest.json"]=json.dumps(records,ensure_ascii=False,indent=2).encode()
    for name in LOGOS:paths[ROOT/"design-assets"/"branding"/name]=data["branding/"+name]
    p=ROOT/"server.py";h=ROOT/"outdoor.html"
    server=p.read_text();html=h.read_text()
    old='    logo=Path.home()/".kurdway"/"brand-logo.jpg"'
    if old not in server:raise ValueError("Unexpected brand route")
    server=server.replace(old,'    logo=ROOT/"design-assets"/"branding"/"kurdway-en.jpg"\n    if not logo.is_file():logo=Path.home()/".kurdway"/"brand-logo.jpg"',1)
    css='''
/* KURDWAY BRANDING AND PHOTO BUILD */
:root,html{background:#f4f6fa!important}
body{background:#fff;overflow-x:clip}
.brand img{border-radius:50%;object-fit:contain}
.bottom.kw-original-nav{width:min(96%,414px);left:50%;right:auto}
.bottom .kw-nav-art{object-fit:contain}
.home-gallery .cover{padding:10px 8px 55px}
.home-gallery .cover img{object-fit:cover}
@media(min-width:850px){.hero .kw-art{justify-self:center}.bottom.kw-original-nav{width:414px}}
'''
    if "KURDWAY BRANDING AND PHOTO BUILD" in html:raise ValueError("Already installed")
    html=html.replace("</style>",css+"</style>",1).replace('<meta name="theme-color" content="#183d2d">','<meta name="theme-color" content="#202e5c">',1)
    paths[p]=server.encode();paths[h]=html.encode()
    backup=Path.home()/"kurdway-backups"/("BRANDING-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    previous={}
    for f in paths:
        if f.is_symlink() or not f.resolve().is_relative_to(ROOT):raise ValueError("Unsafe target")
        previous[f]=f.read_bytes() if f.exists() else None
        if previous[f] is not None:
            b=backup/f.relative_to(ROOT);b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(previous[f])
    try:
        for f,v in paths.items():f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(v)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for f,v in previous.items():
            if v is None:f.unlink(missing_ok=True)
            else:f.write_bytes(v)
        raise
    print("BRANDING BUILD PASS; original logo verified. Photos installed:",sorted(seen))
    print("Missing approved photos:",sorted(set(REGIONS)-seen))
    print("Browser verification and Poppins font installation still required.")
def main():
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest="action",required=True)
    e=sub.add_parser("export");e.add_argument("zip",type=Path);e.add_argument("--photo-dir",type=Path,default=Path.home()/"KURDWAY"/"kurdway-dev"/"design-assets"/"kurdistan-photos");e.add_argument("--brand-dir",type=Path,default=Path.home()/"KURDWAY"/"BRANDING")
    i=sub.add_parser("install");i.add_argument("zip",type=Path)
    args=a.parse_args()
    if args.action=="export":export(args.zip,args.photo_dir,args.brand_dir)
    else:install(args.zip)
if __name__=="__main__":main()
