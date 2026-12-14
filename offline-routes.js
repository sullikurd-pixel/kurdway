'use strict';
(()=>{
const KEY='kurdway-offline-routes-v1', MAX=10, MAXPTS=20000, MAXSIZE=2000000;
const by=id=>document.getElementById(id);
function valid(r){
    if(!r||typeof r.name!=='string'||r.name.length>80||typeof r.id!=='string'||
       !r.id||r.id.length>100||typeof r.savedAt!=='string'||!Number.isFinite(Date.parse(r.savedAt)))return false;
    if(!Number.isFinite(r.distance_m)||r.distance_m<0)return false;
    const a=r.lines;
    if(!Array.isArray(a)||!a.length||a.length>100||
       a.reduce((n,l)=>n+(Array.isArray(l)?l.length:MAXPTS+1),0)>MAXPTS)return false;
    return a.every(l=>Array.isArray(l)&&l.length>=2&&l.every(p=>Array.isArray(p)&&p.length===2&&
        Number.isFinite(p[0])&&Math.abs(p[0])<=180&&Number.isFinite(p[1])&&Math.abs(p[1])<=90));
}
const regions=['BAŞÛR','BAKUR','ROJAVA','ROJHELAT','OTHER'];
function clean({id,name,savedAt,distance_m,lines,region}){
    const item={id,name,savedAt,distance_m,lines};
    if(regions.includes(region))item.region=region;
    return item;
}
function checked(a){
    if(!Array.isArray(a)||a.length>MAX||!a.every(valid)||new Set(a.map(r=>r.id)).size!==a.length)
        throw Error('Invalid saved routes');
    return a.map(clean);
}
function read(){
    const raw=localStorage.getItem(KEY)||'[]';
    if(raw.length>MAXSIZE)throw Error('Route storage limit reached');
    return checked(JSON.parse(raw));
}
function write(a){
    const raw=JSON.stringify(checked(a));
    if(raw.length>MAXSIZE)throw Error('Route storage limit reached');
    localStorage.setItem(KEY,raw);
}
window.KurdwayOfflineRoutes={save(route,name){
    const g=route?.geometry;
    if(!g||!['LineString','MultiLineString'].includes(g.type))throw Error('Calculate or import a route first');
    const r={id:crypto.randomUUID(),name:String(name||'My route').slice(0,80),
        savedAt:new Date().toISOString(),distance_m:route.distance_m,
        lines:(g.type==='LineString'?[g.coordinates]:g.coordinates).map(l=>l.map(p=>p.slice(0,2)))};
    const a=read();
    if(a.length>=MAX)throw Error('Delete an old offline route first');
    write([...a,r]);
    return r.id;
}};
if(!by('routes'))return;

// Draft translations, including safety notices, require professional review.
const copy={
    heading:['Offline routes','ڕێڕەوەکانی بێ ئینتەرنێت','Rêyên bê înternet'],
    limits:['Saved lines only. No basemap, weather, rescue connection, automatic rerouting or safety verification. Carry a separate map and navigation equipment.',
        'تەنها هێڵی ڕێڕەوە پاشەکەوتکراوەکان. نەخشەی بنەڕەتی، زانیاریی کەشوهەوا، پەیوەندی بە فریاکەوتن و گۆڕینی خۆکاری ڕێڕەو بەردەست نین. سەلامەتیی ڕێڕەو پشتڕاست نەکراوەتەوە. نەخشە و کەرەستەی ڕێنیشاندانی جیاواز لەگەڵ خۆت ببە.',
        'Tenê xetên rêyên tomarkirî. Nexşeya bingehîn, agahiyên hewayê, girêdana bi alîkariya lezgîn re û guherîna xweber a rêyê tune ne. Ewlehiya rêyê nehatiye piştrastkirin. Nexşe û amûrên rêdîtinê yên din bi xwe re bibe.'],
    saved:['Saved routes on this device','ڕێڕەوە پاشەکەوتکراوەکانی ئەم ئامێرە','Rêyên li ser vê amûrê hatine tomarkirin'],
    legend:['North up · route line only · no basemap','باکوور لە سەرەوەیە · تەنها هێڵی ڕێڕەو · بەبێ نەخشەی بنەڕەتی','Bakur li jor e · tenê xeta rêyê · bê nexşeya bingehîn'],
    gps:['Start GPS','دەستپێکردنی GPS','GPS bide destpêkirin'],
    stop:['Stop GPS','ڕاگرتنی GPS','GPS rawestîne'],
    reverse:['Reverse route view','پیشاندانی پێچەوانەی ڕێڕەو','Rêyê berevajî nîşan bide'],
    storage:['Private storage','هەڵگرتنی تایبەت','Hilanîna taybet'],
    privacy:['Routes stay in this browser until removed or cleared by the device. Export a copy before travel. Keep this page visible while using GPS.',
        'ڕێڕەوەکان لەم وێبگەڕەدا دەمێننەوە تا تۆ یان ئامێرەکە دەیانسڕنەوە. پێش گەشت کۆپییەک هەناردە بکە. لە کاتی بەکارهێنانی GPS ئەم پەڕەیە بە دیارەوە بهێڵە.',
        'Rê di vê gerokê de dimînin heta tu an amûr wan jê bibî. Berî rêwîtiyê kopiyek derxe. Dema ku GPS bi kar tînî vê rûpelê vekirî bihêle.'],
    prepare:['Prepare this page for offline use','ئەم پەڕەیە بۆ بەکارهێنان بەبێ ئینتەرنێت ئامادە بکە','Vê rûpelê ji bo karanîna bê înternet amade bike'],
    export:['Export private route JSON','هەناردەکردنی ڕێڕەوی تایبەت بە JSON','Rêya taybet wek JSON derxe'],
    remove:['Delete selected route','سڕینەوەی ڕێڕەوی هەڵبژێردراو','Rêya hilbijartî jê bibe'],
    restore:['Restore a route or package','گەڕاندنەوەی ڕێڕەو یان پاکەت','Rê an pakêtê vegerîne'],
    packTitle:['Private regional route package','پاکەتی تایبەتی ڕێڕەوەکانی ناوچە','Pakêta taybet a rêyên herêmê'],
    packNote:['Choose a label and routes. The file includes private locations. Lines only, no basemap or guidance.',
        'ناونیشان و ڕێڕەوەکان هەڵبژێرە. فایلەکە شوێنی تایبەت لەخۆ دەگرێت. تەنها هێڵەکان، بەبێ نەخشەی بنەڕەتی یان ڕێنمایی.',
        'Nav û rêyan hilbijêre. Di pelê de cihên taybet hene. Tenê xet, bê nexşeya bingehîn an rêberî.'],
    packRegion:['Collection label','ناوی کۆمەڵە','Navê komê'],
    other:['Other','هی تر','Yên din'],
    packSelect:['Select saved routes','ڕێڕەوە پاشەکەوتکراوەکان هەڵبژێرە','Rêyên tomarkirî hilbijêre'],
    pack:['Export package','هەناردەکردنی پاکەت','Pakêtê derxe'],
    restoredPackage:['Package checked and restored. Safety unverified.','پاکەتەکە پشکنرا و گەڕێندرایەوە. سەلامەتی پشتڕاست نەکراوەتەوە.','Pakêt hat kontrolkirin û vegerandin. Ewlehî nehatiye piştrastkirin.'],
    confirm:['Delete this route from this browser?','ئەم ڕێڕەوە لەم وێبگەڕە بسڕیتەوە؟','Vê rêyê ji vê gerokê jê bibî?'],
    empty:['No saved route. Save one from Maps.','هیچ ڕێڕەوێک پاشەکەوت نەکراوە. لە نەخشەکان ڕێڕەوێک پاشەکەوت بکە.','Rêyek nehatiye tomarkirin. Ji nexşeyan rêyekê tomar bike.'],
    off:['GPS off','GPS ناچالاکە','GPS girtî ye'],
    waiting:['Waiting for GPS…','چاوەڕوانی GPS…','Li benda GPS…'],
    failed:['GPS unavailable','GPS بەردەست نییە','GPS ne berdest e'],
    stale:['Position unavailable or outdated','شوێن بەردەست نییە یان کۆنە','Cih ne berdest e an kevn e'],
    poor:['Low GPS accuracy','وردیی GPS نزمە','Rastiya GPS kêm e'],
    gap:['Distance to line','دووری لە هێڵ','Dûrahiya ji xetê'],
    caution:['Possible deviation. Stop and check your surroundings.','لەوانەیە لە ڕێڕەو لاداتبیت. بوەستە و دەوروبەرت بپشکنە.','Dibe ku tu ji rê derketibî. Bisekine û derdora xwe kontrol bike.'],
    unverified:['Safety unverified','سەلامەتی پشتڕاست نەکراوەتەوە','Ewlehî nehatiye piştrastkirin'],
    start:['Start','دەستپێک','Destpêk'],end:['End','کۆتایی','Dawî'],
    original:['Original direction','ئاراستەی سەرەکی','Arasteya bingehîn'],
    reversed:['Reverse view only','تەنها پیشاندانی پێچەوانە','Tenê dîtina berevajî'],
    unchecked:['Offline availability not checked.','بەردەستبوون بەبێ ئینتەرنێت نەپشکنراوە.','Berdestbûna bê înternet nehatiye kontrolkirin.'],
    cached:['Page saved. Test offline before departure.','پەڕەکە پاشەکەوت کرا. پێش ڕۆیشتن بەبێ ئینتەرنێت تاقی بکەرەوە.','Rûpel hat tomarkirin. Berî çûnê bê înternet biceribîne.'],
    cacheError:['Offline preparation failed. Retry online.','ئامادەکردن سەرکەوتوو نەبوو. بە ئینتەرنێت دووبارە هەوڵ بدەرەوە.','Amadekirin bi ser neket. Bi înternetê dîsa biceribîne.'],
    savedOk:['Route restored','ڕێڕەو گەڕێنرایەوە','Rê hat vegerandin'],
    deleted:['Route deleted','ڕێڕەو سڕایەوە','Rê hat jêbirin'],
    error:['Check the route file and available browser storage.','فایلەکە و بۆشایی وێبگەڕ بپشکنە.','Pel û cihê vala yê gerokê kontrol bike.']
};
let selected=null,reverse=false,watch=null,pos=null,generation=0,locale=0;
let cacheState='unchecked',noticeKey='',gpsState='off';
const t=key=>copy[key][locale];
function notice(key){
    noticeKey=key;
    by('notice').textContent=key?t(key):'';
}
function language(value){
    const lang=value==='ckb'?'ckb':['kmr','ku'].includes(value)?'kmr':'en';
    locale=['en','ckb','kmr'].indexOf(lang);
    document.documentElement.lang=lang;
    document.documentElement.dir=lang==='ckb'?'rtl':'ltr';
    by('locale').value=lang;
    document.title='KurdWay · '+t('heading');
    for(const key of Object.keys(copy)){
        const node=by(key);
        if(node&&node.tagName!=='CANVAS'&&key!=='cache')node.textContent=t(key);
    }
    by('plot').setAttribute('aria-label',t('legend'));
    by('cache').textContent=t(cacheState);
    notice(noticeKey);
    render();
}
function list(preferred){
    try{
        const a=read();
        by('routes').replaceChildren(...a.map(r=>new Option(r.name+' · '+(r.distance_m/1000).toFixed(2)+' km',r.id)));
        selected=a.find(r=>r.id===preferred)||a[0]||null;
        if(selected)by('routes').value=selected.id;
        by('packRoutes').replaceChildren(...a.map(r=>new Option(r.name,r.id,false,r===selected)));
        by('pack').disabled=!selected;
    }catch{
        selected=null;
        by('routes').replaceChildren();
        notice('error');
    }
    reverse=false;
    render();
}
function gap(p,a,b){
 const rad=Math.PI/180,k=6371000*rad,c=Math.cos(p[1]*rad);
 const xy=q=>[(((q[0]-p[0]+540)%360)-180)*k*c,(q[1]-p[1])*k];
 const x=xy(a),y=xy(b),dx=y[0]-x[0],dy=y[1]-x[1],t=Math.max(0,Math.min(1,-(x[0]*dx+x[1]*dy)/(dx*dx+dy*dy||1)));return Math.hypot(x[0]+t*dx,x[1]+t*dy)
}
function render(){
 const c=by('plot'),ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height);
 for(const id of ['remove','reverse','export','gps'])by(id).disabled=!selected;
 by('stop').disabled=watch===null;
 by('gps').disabled=!selected||watch!==null;
 by('position').textContent=t(gpsState);
 ctx.direction='ltr';
 if(!selected){by('details').textContent=t('empty');return}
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
 dot(first,'#187e47',t('start'));dot(last,'#b52f35',t('end'));
 ctx.fillStyle='#183d2d';ctx.font='20px system-ui';ctx.fillText('N ↑',12,26);
 by('details').textContent=(selected.region?'['+(selected.region==='OTHER'?t('other'):selected.region)+'] ':'')+selected.name+' · '+(selected.distance_m/1000).toFixed(2)+' km · '+
    t(reverse?'reversed':'original')+' · '+new Date(selected.savedAt).toLocaleDateString(document.documentElement.lang)+' · '+t('unverified');
 if(!pos)return;
 const age=Date.now()-pos.t;
 if(age<0||age>30000){
    pos=null;
    gpsState='stale';
    by('position').textContent=t(gpsState);
    return;
 }
 if(pos.accuracy>50){
    by('position').textContent=t('poor')+' ±'+Math.ceil(pos.accuracy)+' m';
    return;
 }
 dot(pos.p,'#235bc2','GPS');
 let d=Infinity;
 for(const l of lines)for(let i=1;i<l.length;i++)d=Math.min(d,gap(pos.p,l[i-1],l[i]));
 by('position').textContent='GPS ±'+Math.ceil(pos.accuracy)+' m · '+t('gap')+' '+Math.round(d)+' m · '+
    t(d>Math.max(60,pos.accuracy*2)?'caution':'unverified');
}
function stop(state='off'){
    generation++;
    const active=watch;
    watch=null;
    pos=null;
    gpsState=state;
    if(active!==null)navigator.geolocation.clearWatch(active);
    render();
}
by('routes').onchange=()=>{
    stop();
    list(by('routes').value);
};
by('reverse').onclick=()=>{reverse=!reverse;render()};
by('remove').onclick=()=>{
    if(!selected||!confirm(t('confirm')))return;
    try{
        stop();
        write(read().filter(r=>r.id!==selected.id));
        list();
        notice('deleted');
    }catch{notice('error')}
};
by('export').onclick=()=>{
    if(!selected)return;
    const blob=new Blob([JSON.stringify({format:'kurdway-private-route-v1',route:selected})],
        {type:'application/json'});
    download(blob,'kurdway-private-route.json');
};
// Portable, user-labelled route collections. A checksum detects damaged files,
// never geographic authenticity or permission to start guidance.
const FORMAT='kurdway-region-routes-v1';

async function checksum(payload){
    const bytes=new TextEncoder().encode(JSON.stringify(payload));
    if(bytes.length>MAXSIZE)throw Error('Package too large');
    const digest=await crypto.subtle.digest('SHA-256',bytes);
    return Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('');
}
function download(blob,name){
    const url=URL.createObjectURL(blob);
    const a=document.createElement('a');
    a.href=url;
    a.download=name;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
}
by('pack').onclick=async()=>{
    try{
        const ids=new Set(Array.from(by('packRoutes').selectedOptions,o=>o.value));
        const routes=read().filter(r=>ids.has(r.id));
        const region=by('region').value;
        if(!routes.length||routes.length!==ids.size||!regions.includes(region))throw Error();
        const payload={format:FORMAT,region,coverage:'lines_only',navigation_allowed:false,
            languages:['en','ckb','kmr'],routes};
        const blob=new Blob([JSON.stringify({payload,sha256:await checksum(payload)})],
            {type:'application/json'});
        if(blob.size>MAXSIZE)throw Error();
        download(blob,'kurdway-region-routes.json');
    }catch{notice('error')}
};
async function restorePackage(value){
    const p=value.payload;
    if(p.format!==FORMAT||p.coverage!=='lines_only'||p.navigation_allowed!==false||
       !regions.includes(p.region)||typeof value.sha256!=='string'||
       await checksum(p)!==value.sha256)throw Error();
    const routes=checked(p.routes);
    if(!routes.length)throw Error();
    // One atomic setItem, after validation of the whole collection. A retry is idempotent.
    const all=read();
    for(const route of routes){
        const prior=all.find(r=>r.id===route.id);
        const item={...route,region:p.region};
        if(!prior)all.push(item);
        else if(JSON.stringify({...prior,region:p.region})!==JSON.stringify(item))throw Error();
    }
    write(all);
    return routes[0].id;
}
by('import').onchange=async e=>{
    try{
        const file=e.target.files[0];
        if(!file)return;
        if(file.size>MAXSIZE)throw Error();
        const value=JSON.parse(await file.text());
        if(value?.payload?.format===FORMAT){
            const first=await restorePackage(value);
            stop();
            list(first);
            notice('restoredPackage');
            return;
        }
        if(value.format!=='kurdway-private-route-v1'||!valid(value.route))throw Error();
        const route={...clean(value.route),id:crypto.randomUUID()};
        write([...read(),route]);
        stop();
        list(route.id);
        notice('savedOk');
    }catch{notice('error')}
    finally{e.target.value=''}
};
by('gps').onclick=()=>{
    if(watch!==null||!selected||document.hidden)return;
    if(!navigator.geolocation)return stop('failed');
    const ticket=++generation;
    gpsState='waiting';
    const current=()=>ticket===generation&&!document.hidden;
    try{
        watch=navigator.geolocation.watchPosition(fix=>{
            if(!current())return;
            const {longitude:x,latitude:y,accuracy}=fix?.coords||{};
            const time=fix?.timestamp;
            if(!Number.isFinite(x)||Math.abs(x)>180||!Number.isFinite(y)||Math.abs(y)>90||
               !Number.isFinite(accuracy)||accuracy<0||!Number.isFinite(time)||
               time>Date.now()||Date.now()-time>30000){
                pos=null;
                gpsState='stale';
            }else if(!pos||time>pos.t){
                pos={p:[x,y],accuracy,t:time};
            }
            render();
        },()=>{if(current())stop('failed')},
        {enableHighAccuracy:true,maximumAge:5000,timeout:20000});
        render();
    }catch{stop('failed')}
};
by('stop').onclick=()=>stop();
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
window.addEventListener('pagehide',()=>stop());
window.addEventListener('storage',event=>{
    if(event.key===KEY||event.key===null){
        stop();
        list(selected?.id);
    }
});
setInterval(()=>{if(pos)render()},5000);
by('prepare').onclick=async()=>{
    by('prepare').disabled=true;
    try{
        const reg=await navigator.serviceWorker.register('/offline-routes-sw.js',{scope:'/offline-routes'});
        const worker=reg.installing||reg.waiting||reg.active;
        if(!worker)throw Error();
        if(worker.state!=='activated')await new Promise((ok,bad)=>{
            const timer=setTimeout(()=>bad(Error()),20000);
            worker.addEventListener('statechange',()=>{
                if(['activated','redundant'].includes(worker.state)){
                    clearTimeout(timer);
                    if(worker.state==='activated')ok();else bad(Error());
                }
            });
        });
        const cache=await caches.open('kurdway-offline-route-shell-v3');
        for(const path of ['/offline-routes','/offline-routes.js','/offline-routes.css']){
            if(!await cache.match(path))throw Error();
        }
        cacheState='cached';
    }catch{cacheState='cacheError'}
    finally{
        by('cache').textContent=t(cacheState);
        by('prepare').disabled=false;
    }
};
by('locale').onchange=()=>{
    const value=by('locale').value;
    language(value);
    try{localStorage.setItem('kurdway-language',value==='kmr'?'ku':value)}catch{/* session only */}
};
let preferred;
try{preferred=localStorage.getItem('kurdway-language')}catch{/* session only */}
language(preferred);
list();
})();
