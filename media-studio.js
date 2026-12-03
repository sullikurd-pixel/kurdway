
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
