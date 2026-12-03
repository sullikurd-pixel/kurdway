#!/usr/bin/env python3
"""Public KURDSHOP Arts and Geography photo collection for private review only."""
import argparse, csv, hashlib, io, json, re, time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin,urlsplit,parse_qs,urlencode
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from PIL import Image,ImageOps
BASE="https://kurdshop.net"
AGENT="KurdwayPhotoCollector/1.3"
Image.MAX_IMAGE_PIXELS=40_000_000
def classify(title,alt,url):
    import unicodedata
    value=unicodedata.normalize("NFKD"," ".join((title,alt,url)).casefold())
    value="".join(c for c in value if not unicodedata.combining(c))
    groups={"mountains":r"mountain|qandil|qendil|halgurd|cilo|zagros|summit|peak","water":r"waterfall|river|lake|spring|stream","heritage":r"castle|citadel|historic|archaeolog|monument|heritage","settlements":r"village|city|town","nature":r"nature|forest|valley|landscape|cave"}
    regions={"basur":r"basur|bashur|southern kurdistan|iraqi kurdistan|erbil|duhok|sulaymaniyah|rawanduz","rojhilat":r"rojhilat|eastern kurdistan|iranian kurdistan|sanandaj|mahabad|marivan","bakur":r"bakur|northern kurdistan|hakkari|diyarbakir|cilo|van lake","rojava":r"rojava|western kurdistan|afrin|qamishli|kobani"}
    hits=[k for k,v in regions.items() if re.search(v,value)]
    cats=[k for k,v in groups.items() if re.search(v,value)]
    return dict(suggested_region=hits[0] if len(hits)==1 else "unclassified",suggested_category=cats[0] if len(cats)==1 else "unclassified",suggested_alt=alt.strip()[:160],classification_basis="unverified article title, alt and image URL; not image recognition")
def local(u):
    p=urlsplit(u)
    return p.scheme=="https" and p.netloc.lower() in ("kurdshop.net","www.kurdshop.net")
def page_url(u,section="arts"):
    if not local(u):return None
    p=urlsplit(u)
    if re.fullmatch(rf"/en/{section}/\d+/?",p.path):return BASE+p.path.rstrip("/")
    if p.path.rstrip("/")=="/en/"+section:
        n=parse_qs(p.query).get("page",["1"])[0]
        if n.isdigit() and 1<=int(n)<=1000:return BASE+"/en/"+section+("?"+urlencode({"page":int(n)}) if int(n)>1 else "")
    return None
class Collector:
    def __init__(self,a):
        self.a=a;self.root=a.output.expanduser()
        for d in ("originals","optimized","pending-review","metadata","reports"):(self.root/d).mkdir(parents=True,exist_ok=True)
        self.s=requests.Session();self.s.headers["User-Agent"]=AGENT
        self.last=0;self.robots={};self.stop=False;self.errors=[]
        self.manifest=self.root/"metadata/images.jsonl"
        self.records=[json.loads(l) for l in self.manifest.read_text().splitlines()] if self.manifest.exists() else []
        self.hashes={r["sha256"] for r in self.records};self.urls={r["image_url"] for r in self.records}
    def raw(self,u,limit):
        if not local(u):raise ValueError("External URL")
        time.sleep(max(0,self.a.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic()
        with self.s.get(u,timeout=(15,45),stream=True,allow_redirects=False) as r:
            if r.status_code in (401,403,429,503):
                self.stop=True;raise RuntimeError("Server returned "+str(r.status_code)+"; stopped")
            if r.is_redirect:raise ValueError("Redirect skipped")
            if r.status_code==404:return None
            r.raise_for_status()
            b=bytearray()
            for chunk in r.iter_content(65536):
                b.extend(chunk)
                if len(b)>limit:raise ValueError("Response too large")
            return bytes(b)
    def get(self,u,limit):
        host=urlsplit(u).netloc
        if host not in self.robots:
            rp=RobotFileParser();rp.set_url("https://"+host+"/robots.txt")
            try:
                b=self.raw(rp.url,512000)
                if b is not None and b.lstrip().startswith(b"<"):
                    soup=BeautifulSoup(b,"html.parser")
                    title=soup.title.get_text(" ",strip=True) if soup.title else ""
                    body=soup.get_text(" ",strip=True)
                    if title.casefold()=="404 - file not found - /robots.txt" and "unable to find /robots.txt on our server" in body.casefold():
                        print("ROBOTS: confirmed soft-404 (file absent); continuing with rate limits",flush=True)
                        b=None
                    else:
                        raise ValueError("Invalid robots.txt; stopping conservatively")
                rp.parse(b.decode("utf-8",errors="replace").splitlines() if b is not None else [])
                self.a.delay=max(self.a.delay,rp.crawl_delay(AGENT) or 0,rp.crawl_delay("*") or 0)
                self.robots[host]=rp
            except Exception:
                self.stop=True;raise
        if not self.robots[host].can_fetch(AGENT,u):raise ValueError("robots.txt disallows URL")
        return self.raw(u,limit)
    def save(self,u,page,title,alt):
        b=self.get(u,25*1024*1024)
        if b is None:return
        digest=hashlib.sha256(b).hexdigest()
        if digest in self.hashes:return
        with Image.open(io.BytesIO(b)) as im:
            fmt=im.format
            if fmt not in ("JPEG","PNG","WEBP","GIF") or min(im.size)<240 or max(im.size)<480 or im.width*im.height>40_000_000:return
            im=ImageOps.exif_transpose(im).convert("RGB");w,h=im.size
            name=digest[:24];ext={"JPEG":"jpg","PNG":"png","WEBP":"webp","GIF":"gif"}[fmt]
            orig=self.root/"originals"/(name+"."+ext);opt=self.root/"optimized"/(name+".webp")
            im.thumbnail((1600,1600),Image.Resampling.LANCZOS);im.save(opt,"WEBP",quality=78,method=4);orig.write_bytes(b)
        rec=dict(sha256=digest,image_url=u,source_page=page,page_title=title,alt=alt,source="KURDSHOP",photographer=None,license="unverified",publication_allowed=False,location_verified=False,width=w,height=h,original=str(orig.relative_to(self.root)),optimized=str(opt.relative_to(self.root)),optimized_bytes=opt.stat().st_size)
        rec.update(classify(title,alt,u))
        with self.manifest.open("a",encoding="utf-8") as f:f.write(json.dumps(rec,ensure_ascii=False)+"\n")
        (self.root/"pending-review"/(name+".json")).write_text(json.dumps(rec,ensure_ascii=False,indent=2))
        self.records.append(rec);self.hashes.add(digest);print("SAVED",name,w,h,flush=True)
    def run(self):
        queue=deque([BASE+"/en/"+self.a.section]);visited=set();attempts=0
        try:
            while queue and len(visited)<self.a.max_pages and attempts<self.a.max_images and not self.stop:
                u=queue.popleft()
                if u in visited:continue
                visited.add(u);print("PAGE",u,flush=True)
                try:
                    b=self.get(u,5*1024*1024)
                    if b is None:continue
                    soup=BeautifulSoup(b,"html.parser");title=soup.title.get_text(strip=True) if soup.title else ""
                    for a in soup.select("a[href]"):
                        p=page_url(urljoin(u,a["href"]),self.a.section)
                        if p and p not in visited and p not in queue:queue.append(p)
                    for tag in soup.select('img, picture source, meta[property="og:image"], a[href]'):
                        if self.stop or attempts>=self.a.max_images:break
                        vals=[]
                        if tag.name=="a":
                            href=tag.get("href","")
                            if re.search(r"\.(?:jpe?g|png|webp|gif)(?:\?|$)",href,re.I):vals.append(href)
                        elif tag.name=="meta":vals.append(tag.get("content",""))
                        else:
                            vals.extend(tag.get(k,"") for k in ("src","data-src","data-lazy-src","data-original","data-full","data-full-src"))
                            for k in ("srcset","data-srcset"):vals.extend(x.strip().split()[0] for x in tag.get(k,"").split(",") if x.strip())
                        for val in vals:
                            if self.stop or attempts>=self.a.max_images:break
                            if not val:continue
                            img=urljoin(u,val.strip()).split("#")[0]
                            if not local(img) or urlsplit(img).path.lower().endswith(".svg") or img in self.urls or re.search(r"/(?:logo|icons?|avatars?|flags?|sprites?)(?:[./_-]|$)",urlsplit(img).path,re.I):continue
                            self.urls.add(img);attempts+=1
                            try:self.save(img,u,title,str(tag.get("alt",""))[:300])
                            except Exception as e:self.errors.append({"url":img,"error":str(e)});print("SKIP",img,e,flush=True)
                except Exception as e:self.errors.append({"url":u,"error":str(e)});print("SKIP",u,e,flush=True)
        finally:
            report=dict(pages_visited=len(visited),image_attempts=attempts,unique_saved_total=len(self.records),stopped_by_server=self.stop,pending_pages=list(queue),errors=self.errors,public_launch_approved=False)
            (self.root/"reports/latest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
            if self.records:
                with (self.root/"metadata/images.csv").open("w",encoding="utf-8-sig",newline="") as f:
                    writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in self.records for k in r)));writer.writeheader();writer.writerows(self.records)
            print("SAVED TOTAL:",len(self.records),"PRIVATE REVIEW:",self.root,flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--section",choices=["arts","geography"],default="arts")
    p.add_argument("--output",type=Path)
    p.add_argument("--max-pages",type=int,default=100);p.add_argument("--max-images",type=int,default=500);p.add_argument("--delay",type=float,default=2)
    a=p.parse_args()
    if not 2<=a.delay<=120 or not 1<=a.max_pages<=1000 or not 1<=a.max_images<=10000:p.error("Invalid limits")
    if a.output is None:a.output=Path.home()/("KURDWAY/photo-library/kurdshop-"+a.section)
    Collector(a).run()
if __name__=="__main__":main()
