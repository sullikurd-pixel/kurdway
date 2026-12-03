#!/usr/bin/env python3
"""Consolidated private browser media studio. No media uploads or cloud processing."""
from pathlib import Path
from datetime import datetime,timezone
import subprocess,sys,shutil
ROOT=Path(__file__).resolve().parent
HTML=r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>KURDWAY Media Studio</title><link rel="icon" href="/brand-logo"><link rel="stylesheet" href="/media-studio.css"></head><body>
<header><a href="/outdoor.html#home"><img src="/brand-logo" alt="" width="42" height="42"> KURDWAY <small>by Sulli Kurd</small></a><span>Private studio</span></header>
<main><h1>Create your adventure film</h1><p>Choose photos and video clips, arrange the sequence and generate a silent adventure film on this device. Nothing is uploaded. Keep your original files.</p>
<div class="layout"><section><h2>1. Your clips</h2><label class="picker">Choose photos and videos<input id="files" type="file" accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,video/quicktime" multiple></label><label class="picker">Capture with camera<input id="camera" type="file" accept="image/jpeg,image/png,video/mp4,video/quicktime" capture="environment"></label><p class="note">Camera capture depends on the device. Maximum 12 clips and 200 MB total.</p><div id="clips"></div><button id="clear" type="button">Clear clips</button></section>
<section><h2>2. Film settings</h2><label for="ratio">Format</label><select id="ratio"><option value="vertical">9:16 · Reels / TikTok</option><option value="landscape">16:9 · YouTube</option><option value="square">1:1 · Feed</option></select><label for="quality">Resolution</label><select id="quality"><option value="720">HD 720</option><option value="1080">Full HD 1080</option></select><label for="look">Color style</label><select id="look"><option value="natural">Natural</option><option value="warm">Warm outdoors</option><option value="cinema">Cinema contrast</option><option value="mono">Black &amp; white</option></select><label for="seconds">Seconds per photo / maximum per video</label><select id="seconds"><option value="3">3</option><option value="5" selected>5</option><option value="8">8</option></select><label for="title">Film title (optional)</label><input id="title" maxlength="70" placeholder="My mountain adventure"><label for="transition">Transitions</label><select id="transition"><option value="fade">Fade through black</option><option value="cut">Straight cut</option></select><label for="stats">Optional trip details (your own text)</label><input id="stats" maxlength="80" placeholder="Distance · elevation · location"><p class="note">Details are not GPS-verified. They are included only if you enter them. Video audio is muted; no music is added.</p><button class="primary" id="render" type="button">Create film</button><button id="cancel" type="button" disabled>Cancel</button><progress id="progress" max="100" value="0"></progress><p id="status" role="status">Ready. Add clips to begin.</p></section>
<section class="preview"><h2>3. Preview and export</h2><canvas id="canvas" width="720" height="1280" aria-label="Film preview"></canvas><video id="output" controls playsinline hidden></video><div class="actions"><a id="download" hidden>Download film</a><button id="share" type="button" disabled>Share film</button><button id="deleteOutput" type="button" disabled>Delete generated film</button></div><p class="note">The browser chooses a supported MP4 or WebM encoder. Sharing uses your device share sheet where supported. Export before closing; the gallery is temporary and not account-synced.</p></section></div></main><script src="/media-studio.js" defer></script></body></html>'''
CSS=r'''*{box-sizing:border-box}body{margin:0;background:#f5f6fa;color:#202e5c;font:16px system-ui,sans-serif}header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 20px;background:white;border-bottom:1px solid #dfe4ee}header a{display:flex;align-items:center;gap:8px;text-decoration:none;color:inherit;font-weight:800}header small{font-weight:500;font-size:11px}main{max-width:1280px;margin:auto;padding:20px}h1{font-size:clamp(25px,4vw,40px);margin:8px 0}h2{font-size:20px;margin-top:0}.layout{display:grid;grid-template-columns:1fr 1fr 1.1fr;gap:16px;align-items:start}section{padding:18px;border:1px solid #dfe4ee;border-radius:18px;background:white;min-width:0}label{display:block;font-weight:650;margin-top:14px}input,select,button,a#download{font:inherit;min-height:44px;border-radius:10px;padding:10px;border:1px solid #cbd3e1}input:not([type=file]),select{width:100%;margin-top:5px}input[type=file]{width:100%;font-size:13px}.picker{padding:12px;background:#eef1f7;border-radius:12px}.note{font-size:13px;color:#516079;line-height:1.55}.clip{display:grid;grid-template-columns:64px minmax(0,1fr);gap:10px;align-items:center;padding:10px 0;border-bottom:1px solid #dfe4ee}.clip img,.clip video{width:64px;height:64px;object-fit:cover;border-radius:10px}.clip p{overflow-wrap:anywhere;margin:0;font-size:13px}.clip button{min-width:44px;padding:6px;margin:3px}button,a#download{background:#202e5c;color:white;border:0;text-decoration:none;cursor:pointer;margin-top:8px;display:inline-flex;align-items:center;justify-content:center}button.primary{background:#ffdb65;color:#202e5c;font-weight:750;width:100%}button:disabled{opacity:.5;cursor:default}canvas,video#output{width:100%;max-height:62vh;object-fit:contain;background:#111;border-radius:12px}progress{width:100%;margin-top:14px}.actions{display:flex;flex-wrap:wrap;gap:8px}#status{overflow-wrap:anywhere;line-height:1.5}[hidden]{display:none!important}:focus-visible{outline:3px solid #b88913;outline-offset:3px}@media(max-width:900px){.layout{grid-template-columns:1fr 1fr}.preview{grid-column:span 2}}@media(max-width:600px){main{padding:12px}.layout{grid-template-columns:1fr}.preview{grid-column:auto}section{padding:15px}header{padding:10px 12px}header small{display:none}}'''
JS=r'''
'use strict';
const by=id=>document.getElementById(id);
const clips=[];
const allowed=new Set(['image/jpeg','image/png','image/webp','video/mp4','video/webm','video/quicktime']);
const MAX=200*1024*1024;
let busy=false,cancelled=false,result=null,resultURL=null;
const mk=(tag,text)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e};
const status=t=>by('status').textContent=t;
function invalidate(){if(resultURL)URL.revokeObjectURL(resultURL);resultURL=null;result=null;by('output').pause();by('output').removeAttribute('src');by('output').load();by('output').hidden=true;by('download').hidden=true;by('download').removeAttribute('href');by('share').disabled=true;by('deleteOutput').disabled=true;by('canvas').hidden=false}
function button(label,fn,disabled=false){const b=mk('button',label);b.type='button';b.disabled=busy||disabled;b.onclick=fn;return b}
function gallery(){by('clips').replaceChildren();clips.forEach((c,i)=>{const row=mk('article');row.className='clip';const media=mk(c.file.type.startsWith('image/')?'img':'video');media.src=c.url;media.alt='';if(media.tagName==='VIDEO'){media.muted=true;media.preload='metadata';media.playsInline=true}const info=mk('div');info.append(mk('p',c.file.name),button('↑',()=>{invalidate();[clips[i-1],clips[i]]=[clips[i],clips[i-1]];gallery()},i===0),button('↓',()=>{invalidate();[clips[i+1],clips[i]]=[clips[i],clips[i+1]];gallery()},i===clips.length-1),button('Remove',()=>{invalidate();URL.revokeObjectURL(c.url);clips.splice(i,1);gallery()}));row.append(media,info);by('clips').append(row)});by('render').disabled=busy||!clips.length;by('clear').disabled=busy}
function add(input){if(busy)return;let skipped=0;for(const f of input.files){if(!allowed.has(f.type)||!f.size||clips.length>=12||clips.reduce((n,x)=>n+x.file.size,0)+f.size>MAX){skipped++;continue}clips.push({file:f,url:URL.createObjectURL(f)})}input.value='';invalidate();gallery();status(clips.length+' clips selected'+(skipped?' · '+skipped+' unsupported or over limit':''))}
by('files').onchange=e=>add(e.target);by('camera').onchange=e=>add(e.target);
by('clear').onclick=()=>{invalidate();for(const c of clips)URL.revokeObjectURL(c.url);clips.length=0;gallery();status('Gallery cleared.')};
by('deleteOutput').onclick=()=>{invalidate();status('Generated film removed from this session.')};
const mimeTypes=['video/mp4;codecs=avc1.42001f','video/mp4','video/webm;codecs=vp8','video/webm'];
function waitMedia(el,event){return new Promise((resolve,reject)=>{let timer;const clean=()=>{clearTimeout(timer);el.removeEventListener(event,ok);el.removeEventListener('error',bad)};const ok=()=>{clean();resolve()};const bad=()=>{clean();reject(Error('A clip could not be decoded. Try a supported format.'))};el.addEventListener(event,ok,{once:true});el.addEventListener('error',bad,{once:true});timer=setTimeout(bad,15000)})}
function drawCover(ctx,media,w,h){const mw=media.videoWidth||media.naturalWidth,mh=media.videoHeight||media.naturalHeight;if(!mw||!mh||mw*mh>100000000)throw Error('Unsupported media dimensions');const scale=Math.max(w/mw,h/mh);ctx.drawImage(media,(w-mw*scale)/2,(h-mh*scale)/2,mw*scale,mh*scale)}
function tick(){return new Promise(resolve=>requestAnimationFrame(resolve))}
function fitText(ctx,text,max){let s=text;while(s.length>1&&ctx.measureText(s).width>max)s=s.slice(0,-1);return s===text?s:s.slice(0,-1)+'…'}
function paint(ctx,media,w,h,look,title,stats,t,duration,fade,index){
 ctx.fillStyle='#111';ctx.fillRect(0,0,w,h);
 ctx.filter=({natural:'none',warm:'sepia(0.12) saturate(1.15)',cinema:'contrast(1.17) saturate(0.84)',mono:'grayscale(1)'})[look]||'none';
 drawCover(ctx,media,w,h);ctx.filter='none';
 if(index===0&&(title||stats)){const grad=ctx.createLinearGradient(0,h*.65,0,h);grad.addColorStop(0,'transparent');grad.addColorStop(1,'rgba(0,0,0,.8)');ctx.fillStyle=grad;ctx.fillRect(0,h*.65,w,h*.35);ctx.fillStyle='white';ctx.font='bold '+Math.round(w*.055)+'px system-ui';ctx.fillText(fitText(ctx,title,w*.86),w*.07,h*.83);ctx.font=Math.round(w*.032)+'px system-ui';ctx.fillText(fitText(ctx,stats,w*.86),w*.07,h*.89)}
 if(fade){const alpha=1-Math.min(1,t/.35,(duration-t)/.35);ctx.fillStyle='rgba(0,0,0,'+Math.max(0,alpha)+')';ctx.fillRect(0,0,w,h)}
}
by('cancel').onclick=()=>{cancelled=true;status('Cancelling…')};
by('render').onclick=async()=>{
 if(busy||!clips.length)return;
 if(!window.MediaRecorder||!by('canvas').captureStream){status('This browser does not support local film recording. Try an updated desktop browser.');return}
 busy=true;cancelled=false;invalidate();gallery();by('cancel').disabled=false;by('files').disabled=true;by('camera').disabled=true;by('progress').value=0;
 let stream,rec,recording,media;const chunks=[];let totalBytes=0;
 try{
  const c=by('canvas'),s=Number(by('quality').value),ratio=by('ratio').value,sec=Number(by('seconds').value);
  c.width=ratio==='landscape'?Math.round(s*16/9/2)*2:s;c.height=ratio==='vertical'?Math.round(s*16/9/2)*2:s;
  const ctx=c.getContext('2d',{alpha:false});if(!ctx)throw Error('Canvas unavailable');
  const look=by('look').value,title=by('title').value,stats=by('stats').value,fade=by('transition').value==='fade';
  stream=c.captureStream(30);const mime=mimeTypes.find(x=>MediaRecorder.isTypeSupported(x));
  if(!mime)throw Error('No supported video encoder');
  rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:s===1080?6500000:3500000});
  rec.ondataavailable=e=>{if(e.data.size){totalBytes+=e.data.size;if(totalBytes>MAX){cancelled=true;return}chunks.push(e.data)}};
  recording=new Promise((resolve,reject)=>{rec.onstop=resolve;rec.onerror=()=>reject(Error('Video encoder failed'))});recording.catch(()=>{});
  ctx.fillStyle='#111';ctx.fillRect(0,0,c.width,c.height);rec.start(500);
  for(let i=0;i<clips.length;i++){
   if(cancelled)throw Error('Film creation cancelled.');
   const item=clips[i],isVideo=item.file.type.startsWith('video/');
   media=mk(isVideo?'video':'img');if(isVideo){media.muted=true;media.playsInline=true;media.preload='auto'}
   if(rec.state==='recording')rec.pause();
   const loaded=waitMedia(media,isVideo?'loadeddata':'load');media.src=item.url;await loaded;
   if(cancelled)throw Error('Film creation cancelled.');
   let duration=isVideo?Math.min(sec,media.duration):sec;if(!Number.isFinite(duration)||duration<=0)throw Error('Invalid video duration');
   paint(ctx,media,c.width,c.height,look,title,stats,0,duration,fade,i);
   if(isVideo)await media.play();if(rec.state==='paused')rec.resume();
   const begin=performance.now();
   while(true){if(cancelled||document.hidden)throw Error('Film creation stopped. Keep this page visible while rendering.');const t=(performance.now()-begin)/1000;if(t>=duration)break;paint(ctx,media,c.width,c.height,look,title,stats,t,duration,fade,i);by('progress').value=100*(i+t/duration)/clips.length;status('Rendering clip '+(i+1)+' of '+clips.length);await tick()}
   if(isVideo)media.pause();media.removeAttribute('src');media=null;
  }
  rec.stop();await recording;if(cancelled||!chunks.length)throw Error('No film generated');
  const type=rec.mimeType||mime,ext=type.includes('mp4')?'mp4':'webm';result=new File(chunks,'kurdway-adventure.'+ext,{type:type.split(';')[0]});resultURL=URL.createObjectURL(result);by('output').src=resultURL;by('output').hidden=false;by('canvas').hidden=true;by('download').href=resultURL;by('download').download=result.name;by('download').hidden=false;by('share').disabled=!(navigator.share&&navigator.canShare?.({files:[result]}));by('deleteOutput').disabled=false;by('progress').value=100;status('Film ready · '+ext.toUpperCase()+' · '+(result.size/1048576).toFixed(1)+' MB. Preview before sharing.');
 }catch(e){if(rec&&rec.state!=='inactive')rec.stop();invalidate();status(e.message||'Film creation failed.')}
 finally{if(media&&media.tagName==='VIDEO')media.pause();if(stream)stream.getTracks().forEach(t=>t.stop());busy=false;by('cancel').disabled=true;by('files').disabled=false;by('camera').disabled=false;gallery()}
};
by('share').onclick=async()=>{if(!result||!navigator.canShare?.({files:[result]}))return;try{await navigator.share({files:[result],title:'KURDWAY adventure'})}catch(e){if(e.name!=='AbortError')status('Sharing unavailable. Download the film instead.')}};
window.addEventListener('pagehide',()=>{cancelled=true;for(const c of clips)URL.revokeObjectURL(c.url);if(resultURL)URL.revokeObjectURL(resultURL)});
gallery();
'''
TEST=r'''
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed
ROOT=Path(__file__).resolve().parent
def test_private_media_shell():
    c=TestClient(app,base_url="http://localhost")
    for p in ("/media-studio","/media-studio.js","/media-studio.css"):
        assert c.get(p).status_code==200
        assert preview_allowed("GET",p)
        assert not preview_allowed("POST",p)
    assert c.get("/media-studio").headers["content-security-policy"].find("connect-src 'none'")>=0
def test_media_no_upload():
    s=(ROOT/"media-studio.js").read_text()
    assert "MediaRecorder" in s and "captureStream" in s
    assert "fetch(" not in s and "XMLHttpRequest" not in s
    assert "revokeObjectURL" in s
    assert "navigator.share" in s
'''
def main():
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":raise SystemExit("Wrong branch")
    files=("server.py","platform_preview.py","outdoor.html","media-studio.html","media-studio.css","media-studio.js","test_media_build.py")
    old={n:(ROOT/n).read_text() if (ROOT/n).exists() else None for n in files}
    if any((ROOT/n).is_symlink() for n in files):raise SystemExit("Unsafe source")
    if old["media-studio.html"] is not None:
        if '@app.get("/media-studio")' not in old["server.py"]:raise SystemExit("Partial installation")
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True);print("MEDIA ALREADY INSTALLED");return
    if any(old[n] is not None for n in files[3:]):raise SystemExit("Existing media assets require review")
    new=dict(old)
    new.update({"media-studio.html":HTML,"media-studio.css":CSS,"media-studio.js":JS,"test_media_build.py":TEST})
    anchor='@app.get("/{name}")'
    route='''@app.get("/media-studio")
def media_studio():
    path=ROOT/"media-studio.html"
    if not path.is_file() or path.is_symlink():raise HTTPException(404)
    return FileResponse(path,media_type="text/html",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src blob:; connect-src 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

'''
    if old["server.py"].count(anchor)!=1:raise SystemExit("Unexpected server")
    new["server.py"]=old["server.py"].replace(anchor,route+anchor).replace('"community.css",','"community.css", "media-studio.js", "media-studio.css",',1)
    new["platform_preview.py"]=old["platform_preview.py"].replace('PUBLIC=frozenset({','PUBLIC=frozenset({"/media-studio","/media-studio.js","/media-studio.css",',1)
    anchor='<div class="head"><h2>Plan your adventure</h2></div><div class="tools">'
    if old["outdoor.html"].count(anchor)!=1:raise SystemExit("Unexpected outdoor layout")
    new["outdoor.html"]=old["outdoor.html"].replace(anchor,anchor+'<a class="panel" href="/media-studio"><strong>Media studio</strong><p>Create a private adventure film on this device.</p></a>')
    backup=Path.home()/"kurdway-backups"/("MEDIA-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    for n,v in old.items():
        if v is not None:shutil.copy2(ROOT/n,backup/n)
    try:
        for n,v in new.items():
            (ROOT/n).write_text(v.rstrip()+"\n",encoding="utf-8")
            if n.endswith(".py"):compile(v,n,"exec")
        subprocess.run(["node","--check","media-studio.js"],cwd=ROOT,check=True)
        subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
        subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    except BaseException:
        for n,v in old.items():
            if v is None:(ROOT/n).unlink(missing_ok=True)
            else:(ROOT/n).write_text(v)
        print("MEDIA FAILED — source restored",file=sys.stderr);raise
    print("MEDIA BUILD PASS — restart server and test browser video encoding")
    print("Private silent 720/1080 film creation; actual codec depends on browser. No automatic social posting or persistent gallery.")
if __name__=="__main__":main()
