'use strict';

/* KURDWAY SMART NAME ENGINE V18.8B1 BEGIN */
globalThis.kurdwayAtlasName = (() => {
    "use strict";

    const supported = new Set([
        "en", "ckb", "kmr", "ku",
        "fa", "ar", "tr", "nb", "sv"
    ]);

    function safe(value) {
        return typeof value === "string"
            && value.trim().length > 0
            && Array.from(value).length <= 512
            && !/[\p{Cc}\p{Cs}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u.test(value);
    }

    function script(value) {

        const scripts = new Set();

        for (const char of value) {

            if (!/\p{L}/u.test(char)) continue;

            if (/\p{Script=Latin}/u.test(char)) {
                scripts.add("latin");
            } else if (/\p{Script=Arabic}/u.test(char)) {
                scripts.add("arabic");
            } else {
                scripts.add("other");
            }
        }

        if (!scripts.size) return "unknown";
        if (scripts.size > 1) return "mixed";

        return [...scripts][0];
    }

    function select(tags, language, fallback = "") {

        const p = tags && typeof tags === "object"
            ? tags : {};

        const requested = supported.has(language)
            ? language : "en";

        const result = (value, lang, field) => ({
            name: value,
            language: lang,
            source_field: field,
            script: script(value),
            exact_language: lang === requested
                || (
                    requested === "ckb"
                    && lang.startsWith("ckb-")
                )
                || (
                    requested === "kmr"
                    && lang === "kmr-latn"
                ),
            independently_verified: false,
            navigation_verified: false,
            generated: false
        });

        let keys;

        if (requested === "ckb") {

            keys = [
                ["name:ckb", "ckb"],
                ["name:ckb-Arab", "ckb-arab"],
                ["name:ckb-arab", "ckb-arab"],
                ["name:ku", "ku"],
                ["name:ku-Arab", "ku-arab"],
                ["name:ku-arab", "ku-arab"],
                ["official_name:ckb", "ckb"],
                ["official_name:ku", "ku"]
            ];

        } else if (requested === "kmr") {

            keys = [
                ["name:kmr", "kmr"],
                ["name:kmr-Latn", "kmr-latn"],
                ["name:kmr-latn", "kmr-latn"],
                ["official_name:kmr", "kmr"],
                ["name:ku", "ku"],
                ["name:ku-Latn", "ku-latn"],
                ["name:ku-latn", "ku-latn"],
                ["official_name:ku", "ku"]
            ];

        } else {

            keys = [
                ["name:" + requested, requested],
                ["official_name:" + requested, requested]
            ];
        }

        for (const [key, lang] of keys) {

            const value = p[key];

            if (!safe(value)) continue;

            const actual = script(value);

            if (requested === "ckb"
                && actual !== "arabic") continue;

            if (requested === "kmr"
                && actual !== "latin") continue;

            return result(value, lang, key);
        }

        if (safe(p.name)) {
            return result(p.name, "und", "name");
        }

        return result(
            safe(fallback) ? fallback : "",
            "und",
            null
        );
    }

    return Object.freeze({
        select,
        script,
        safe,
        uiLanguage: lang => lang === "ku" ? "kmr" : lang,
        label: (tags, lang, fallback = "") =>
            select(tags, lang === "ku" ? "kmr" : lang, fallback).name
    });

})();
/* KURDWAY SMART NAME ENGINE V18.8B1 END */


const by=id=>document.getElementById(id);
const panels=[['openExplore','explorePanel'],['openLayers','layerPanel'],['openGPS','gpsPanel'],['openPlan','planPanel'],['openEmergency','emergencyPanel']];
function openPanel(id){
 if(id!=='emergencyPanel')clearEmergency();
 for(const [button,panel] of panels){const show=panel===id;by(panel).hidden=!show;by(button).setAttribute('aria-expanded',String(show));}
}
for(const [button,panel] of panels)by(button).onclick=()=>openPanel(by(panel).hidden?panel:null);
by('closeExplore').onclick=()=>openPanel(null);
document.addEventListener('keydown',e=>{if(e.key==='Escape')openPanel(null);});

const words={en:['Explore mountains','Search peaks','Region','Refresh saved peaks'],ckb:['چیاکان بدۆزەرەوە','گەڕان بۆ لووتکە','ناوچە','لووتکە پاشەکەوتکراوەکان نوێ بکەوە'],ku:['Çiyayan keşif bike','Li lûtkeyan bigere','Herêm','Lûtkeyên tomarkirî nû bike']};
let map,features=[],busy=false,ready=false;
let topoActive=false;
let outdoorActivity='all';
const activityLayers={mountain:['kw-source-peaks','kw-source-peak-names','peak-clusters','cluster-count','peak-fallback','peak-dots','peak-labels'],hiking:['kw-walking-paths','kw-path-names'],cycling:['kw-cycleways'],camping:['kw-camps'],heritage:['kw-heritage','kw-heritage-names'],family:['kw-family','kw-family-names']};
function applyActivity(){
 if(!ready)return;
 for(const [kind,ids] of Object.entries(activityLayers))for(const id of ids)if(map.getLayer(id))map.setLayoutProperty(id,'visibility',outdoorActivity==='all'||outdoorActivity===kind?'visible':'none');
}
const activityHelp={all:'Explore mapped places and trails.',mountain:'Mountain points are not verified hiking routes.',hiking:'Mapped paths and tracks; access and difficulty unknown.',camping:'Mapped campsites only. Permission and conditions unknown.',cycling:'Mapped cycleways. Select cycling in Plan trip for local route calculation.',heritage:'Mapped cultural attractions. Access and opening hours may be unknown.',family:'Mapped picnic and recreation places. Family suitability is not verified.'};
document.querySelectorAll('[data-activity]').forEach(b=>b.onclick=()=>{
 outdoorActivity=b.dataset.activity;
 document.querySelectorAll('[data-activity]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
 by('activityStatus').textContent=activityHelp[outdoorActivity];if(by('activityChoice'))by('activityChoice').value=outdoorActivity;
 applyActivity();openPanel(null);by('activityHint').textContent=activityHelp[outdoorActivity];
});
let selectedPlaceMarker=null, selectedDestination=null;
function selectPlace(f,title){
 if(!ready||f.geometry?.type!=='Point')return;
 const c=f.geometry.coordinates;
 if(!Array.isArray(c)||c.length!==2||!c.every(Number.isFinite)||Math.abs(c[0])>180||Math.abs(c[1])>90)return;
 selectedDestination=c.slice();
 if(selectedPlaceMarker)selectedPlaceMarker.remove();
 const badge=document.createElement('div');badge.className='selected-place-marker';badge.textContent='★ '+title;
 selectedPlaceMarker=new maplibregl.Marker({element:badge,anchor:'bottom'}).setLngLat(c).addTo(map);
}
const favoriteKey='kurdway-map-favorites-v1';
function readMapFavorites(){
 const raw=localStorage.getItem(favoriteKey)||'[]';
 if(raw.length>200000)throw Error('Storage limit');
 const a=JSON.parse(raw);
 if(!Array.isArray(a)||a.length>500)throw Error('Invalid favorites');
 return a.filter(x=>x&&typeof x.key==='string'&&typeof x.title==='string'&&Array.isArray(x.coordinates)&&x.coordinates.length===2&&x.coordinates.every(Number.isFinite)&&Math.abs(x.coordinates[0])<=180&&Math.abs(x.coordinates[1])<=90);
}
function addFavoriteAction(panel,f){
 if(f.geometry?.type!=='Point')return;
 const c=f.geometry.coordinates;
 if(!Array.isArray(c)||c.length!==2||!c.every(Number.isFinite)||Math.abs(c[0])>180||Math.abs(c[1])>90)return;
 const title=panel.querySelector('h2')?.textContent||'Saved place',key=c.map(n=>n.toFixed(5)).join(',');
 const b=document.createElement('button');b.className='favorite-action';
 const status=document.createElement('p');status.setAttribute('role','status');
 function paint(){try{const saved=readMapFavorites().some(x=>x.key===key);b.textContent=saved?'★ Saved':'☆ Save';b.setAttribute('aria-pressed',String(saved));}catch(e){b.disabled=true;status.textContent='Favorites unavailable.';}}
 b.onclick=()=>{try{const a=readMapFavorites(),saved=a.some(x=>x.key===key);if(!saved&&a.length>=500)throw Error('Limit');localStorage.setItem(favoriteKey,JSON.stringify(saved?a.filter(x=>x.key!==key):[...a,{key,title:title.slice(0,200),coordinates:c.slice()}]));paint();renderMapFavorites();status.textContent=saved?'Removed from this device.':'Saved on this device.';}catch(e){status.textContent='Unable to update favorites.';}};
 paint();panel.append(b,status);
}
function renderMapFavorites(){
 const out=by('mapFavorites');if(!out)return;out.replaceChildren();
 try{for(const p of readMapFavorites()){const b=document.createElement('button');b.textContent='★ '+p.title;b.onclick=()=>{if(!ready)return;showOutdoorFeature({geometry:{type:'Point',coordinates:p.coordinates},properties:{name:p.title}},'Saved place');map.flyTo({center:p.coordinates,zoom:12});};out.append(b);}if(!out.children.length)out.textContent='No saved places yet.';}catch(e){out.textContent='Saved places unavailable.';}
}
renderMapFavorites();
function addPlanAction(panel,f){
 if(f.geometry?.type!=='Point')return;

 // KURDWAY SMART START V1
 const props = f.properties || {};
 const mountain =
     props.category === 'mountain' ||
     props.natural === 'peak' ||
     Boolean(props.ele);

 if(mountain){
     const card = document.createElement('section');
     card.id = 'kw-smart-start';
     card.style.padding = '14px';
     card.style.border = '1px solid #d5ded5';
     card.style.borderRadius = '12px';
     card.style.margin = '12px 0';

     const lang = document.getElementById('language')?.value;

     const labels = {
         en: ['Hiking route', 'START',
              'No approved hiking route available.'],
         ckb: ['ڕێڕەوی شاخەوانی', 'دەستپێکردن',
               'ڕێڕەوی پشتڕاستکراوە بەردەست نییە.'],
         ku: ['Rêya çiyageriyê', 'DEST PÊ BIKE',
              'Rêya pejirandî tune ye.']
     };

     const text = labels[lang] || labels.en;

     const heading = document.createElement('h3');
     heading.textContent = text[0];

     const note = document.createElement('p');
     note.textContent = text[2];
     note.setAttribute('role','status');

     const start = document.createElement('button');
     start.id = 'kw-smart-start-button';
     start.type = 'button';
     start.textContent = text[1];
     start.disabled = true;
     start.style.width = '100%';
     start.style.minHeight = '48px';
     start.style.borderRadius = '10px';
     start.style.background = '#184c36';
     start.style.color = '#ffffff';
     start.style.opacity = '0.55';

     card.append(heading,note,start);
     panel.append(card);

     return;
 }

 const b=document.createElement('button');b.textContent='Add to trip plan';b.onclick=()=>window.dispatchEvent(new CustomEvent('kurdway:plan-place',{detail:f.geometry.coordinates.slice()}));panel.append(b);
 const nav=document.createElement('button');nav.type='button';nav.textContent='Directions';nav.onclick=()=>window.dispatchEvent(new CustomEvent('kurdway:navigate-place',{detail:{coordinates:f.geometry.coordinates.slice(),title:panel.querySelector('h2')?.textContent||name(f),kind:f.properties?.natural==='peak'||f.properties?.ele?'Mountain':null}}));panel.append(nav);
}
function mountainPhoto(panel,p){
 const raw=String(p.wikimedia_commons||'');
 const file=raw.startsWith('File:')?raw.slice(5):'';
 const box=document.createElement('div');box.className='mountain-photo';
 const note=document.createElement('p');
 const art=document.createElement('div');art.className='photo-placeholder';art.setAttribute('aria-hidden','true');art.textContent='⛰';box.append(art);
 if(file&&file.length<=240&&!/[\/\\?#<>]/.test(file)&&/\.(jpe?g|png|webp)$/i.test(file)){
 const link=document.createElement('a');link.href='https://commons.wikimedia.org/wiki/File:'+encodeURIComponent(file);link.target='_blank';link.rel='noopener noreferrer';link.textContent='View summit photo and license on Wikimedia Commons';
 const img=document.createElement('img');img.className='summit-photo';img.alt='Source-linked place photograph';img.referrerPolicy='no-referrer';img.loading='lazy';img.hidden=true;
 img.onload=()=>{art.hidden=true;img.hidden=false;note.textContent='Photo linked by OpenStreetMap. See source for author and license.';};
 img.onerror=()=>{img.hidden=true;art.hidden=false;note.textContent='Photo could not load. Open the source below.';};
 img.src='https://commons.wikimedia.org/wiki/Special:FilePath/'+encodeURIComponent(file)+'?width=640';
 box.append(img);note.textContent='Loading source-linked photo…';box.append(note,link);
 }else{note.textContent='Photo not available yet.';box.append(note);}
 panel.append(box);
}
function showOutdoorFeature(f,kind){
 if(kind==='Mountain'&&f.geometry?.type==='Point'){
 const c=f.geometry.coordinates,p=f.properties||{};
 const match=features.find(x=>x.geometry?.type==='Point'&&Math.abs(x.geometry.coordinates[0]-c[0])<0.00015&&Math.abs(x.geometry.coordinates[1]-c[1])<0.00015&&[p.name,p['name:en']].filter(Boolean).some(n=>Object.values(x.properties).includes(n)));
 if(match){openPanel('explorePanel');showProfile(match);return;}
 const properties={...p,ele:p.ele??p.elevation??p.height};
 openPanel('explorePanel');showProfile({...f,properties});return;
 }
 const p=f.properties||{},panel=by('profile');
 panel.replaceChildren();
 const title=document.createElement('h2');title.textContent=p['name:'+by('language').value]||p.name||p['name:en']||kind;panel.append(title);
 for(const [label,value] of [['Type',kind],['Elevation',p.ele],['Surface',p.surface],['Access',p.access],['Difficulty',p.sac_scale],['Opening hours',p.opening_hours],['Toilets',p.toilets],['Wheelchair access',p.wheelchair],['Coordinates',f.geometry?.type==='Point'?f.geometry.coordinates.map(n=>Number(n).toFixed(5)).reverse().join(', '):null],['Source','OpenStreetMap vector map; not field verified']]){
 const row=document.createElement('p');row.textContent=label+': '+(value??'Unknown');panel.append(row);
 }
 addFavoriteAction(panel,f);addPlanAction(panel,f);selectPlace(f,title.textContent);panel.hidden=false;openPanel('explorePanel');by('explorePanel').scrollTop=0;
}
function addOutdoorDetails(){
 const style=map.getStyle();
 const source=style.layers.find(l=>l['source-layer']==='transportation'&&style.sources[l.source]?.type==='vector')?.source;
 if(!source)return;
 const before=style.layers.find(l=>l.type==='symbol')?.id;
 const font=style.layers.find(l=>l.type==='symbol'&&Array.isArray(l.layout?.['text-font'])&&l.layout['text-font'].every(x=>typeof x==='string'))?.layout['text-font'];
 const named=['coalesce',['get','name'],['get','name:en'],['get','name_en'],''];
 const width=['interpolate',['linear'],['zoom'],11,1,16,3,20,5];
 const add=(layer,below)=>{if(!map.getLayer(layer.id))map.addLayer({source,...layer},below);};
 add({id:'kw-walking-paths',type:'line','source-layer':'transportation',minzoom:9,filter:['any',['==',['get','class'],'track'],['all',['==',['get','class'],'path'],['!=',['get','subclass'],'cycleway']]],paint:{'line-color':'#97602d','line-width':width,'line-dasharray':[2,1.4]}},before);
 add({id:'kw-cycleways',type:'line','source-layer':'transportation',minzoom:10,filter:['==',['get','subclass'],'cycleway'],paint:{'line-color':'#087b86','line-width':width,'line-dasharray':[3,1]}},before);
 add({id:'kw-source-peaks',type:'symbol','source-layer':'mountain_peak',minzoom:7,layout:{'icon-image':'kw-mountain','icon-size':1.2,'icon-allow-overlap':true}});
 add({id:'kw-camps',type:'circle','source-layer':'poi',minzoom:10,filter:['any',['==',['get','class'],'camp_site'],['==',['get','subclass'],'camp_site']],paint:{'circle-radius':10,'circle-color':'#bd762c','circle-stroke-color':'white','circle-stroke-width':2}});
 const poiFilter=values=>['any',['in',['get','class'],['literal',values]],['in',['get','subclass'],['literal',values]]];
 const heritageFilter=poiFilter(['castle','ruins','monument','memorial','museum','archaeological_site']);
 const familyFilter=poiFilter(['picnic_site','picnic_table','park','playground','viewpoint']);
 add({id:'kw-heritage',type:'circle','source-layer':'poi',minzoom:10,filter:heritageFilter,paint:{'circle-radius':10,'circle-color':'#7355a0','circle-stroke-color':'white','circle-stroke-width':2}});
 add({id:'kw-family',type:'circle','source-layer':'poi',minzoom:10,filter:familyFilter,paint:{'circle-radius':10,'circle-color':'#27814e','circle-stroke-color':'white','circle-stroke-width':2}});
 for(const [id,kind] of [['kw-heritage','Heritage place'],['kw-family','Recreation place'],['kw-source-peaks','Mountain'],['kw-camps','Campsite'],['kw-walking-paths','Mapped trail'],['kw-cycleways','Mapped cycleway']]){
 map.on('click',id,e=>{if(e.features?.length)showOutdoorFeature(e.features[0],kind);});
 }
 if(!font)return;
 const labels=(id,layer,minzoom,filter,field,placement='point')=>add({id,type:'symbol','source-layer':layer,minzoom,filter,layout:{'symbol-placement':placement,'text-font':font,'text-field':field,'text-size':['interpolate',['linear'],['zoom'],8,11,16,14],'text-padding':2},paint:{'text-color':'#493624','text-halo-color':'#fff','text-halo-width':1.5}});
 labels('kw-source-peak-names','mountain_peak',7,['!=',named,''],['concat',named,['case',['has','ele'],['concat',' · ',['to-string',['get','ele']],' m'],'']]);
 labels('kw-path-names','transportation_name',11,['all',['in',['get','class'],['literal',['path','track']]],['!=',named,'']],named,'line');
 labels('kw-heritage-names','poi',10,['all',heritageFilter,['!=',named,'']],named);
 labels('kw-family-names','poi',10,['all',familyFilter,['!=',named,'']],named);
 labels('kw-outdoor-poi-names','poi',11,['all',['in',['get','class'],['literal',['camp_site','viewpoint','attraction','shelter','drinking_water','spring','picnic_site','alpine_hut','wilderness_hut','waterfall']]],['!=',named,'']],named);
}

let resizePending=false;
function fitMap(){if(!map||resizePending)return;resizePending=true;requestAnimationFrame(()=>{resizePending=false;try{map.resize();}catch(e){console.warn('Map resize failed',e);}});}
window.addEventListener('resize',fitMap);window.addEventListener('pageshow',fitMap);document.addEventListener('fullscreenchange',fitMap);window.visualViewport?.addEventListener('resize',fitMap);
if(window.ResizeObserver)new ResizeObserver(fitMap).observe(by('mountainmap'));
let gpsWatch=null,gpsGeneration=0,gpsMarker=null,gpsPoints=[];
const GPS_LIMIT=10000;
let emergencyGeneration=0;
function clearEmergency(){
 emergencyGeneration++;
 by('emergencyCoords').value='';
 by('emergencyCopy').disabled=true;
 by('emergencyLocate').disabled=false;
 by('emergencyStatus').textContent='No location requested.';
}
by('emergencyClose').onclick=()=>openPanel(null);
by('emergencyLocate').onclick=()=>{
 clearEmergency();
 if(!gpsAllowed()){by('emergencyStatus').textContent='Location unavailable: secure connection and permission required.';return;}
 const generation=emergencyGeneration;
 by('emergencyLocate').disabled=true;
 by('emergencyStatus').textContent='Requesting current position…';
 navigator.geolocation.getCurrentPosition(pos=>{
 if(generation!==emergencyGeneration)return;
 by('emergencyLocate').disabled=false;
 const {latitude,longitude,accuracy,altitude,altitudeAccuracy}=pos.coords;
 if(!Number.isFinite(latitude)||Math.abs(latitude)>90||!Number.isFinite(longitude)||Math.abs(longitude)>180||!Number.isFinite(accuracy)||accuracy<0||!Number.isFinite(new Date(pos.timestamp).getTime())){
 by('emergencyStatus').textContent='Invalid position received. Try again.';return;}
 const height=Number.isFinite(altitude)?Math.round(altitude)+' m (device estimate)':'Unavailable';
 const vertical=Number.isFinite(altitudeAccuracy)&&altitudeAccuracy>=0?Math.round(altitudeAccuracy)+' m':'Unavailable';
 by('emergencyCoords').value=['WGS84 latitude: '+latitude.toFixed(6),'WGS84 longitude: '+longitude.toFixed(6),'Horizontal accuracy: '+Math.round(accuracy)+' m','Altitude: '+height,'Vertical accuracy: '+vertical,'Fix time UTC: '+new Date(pos.timestamp).toISOString()].join('\n');
 by('emergencyStatus').textContent='Last fix: '+new Date(pos.timestamp).toLocaleString()+'. Read or copy these details. No message sent.';
 by('emergencyCopy').disabled=false;
 },err=>{if(generation!==emergencyGeneration)return;by('emergencyLocate').disabled=false;by('emergencyStatus').textContent='No position available. Check permission and try again.';},{enableHighAccuracy:true,maximumAge:0,timeout:20000});
};
by('emergencyCopy').onclick=async()=>{
 try{await navigator.clipboard.writeText(by('emergencyCoords').value);by('emergencyStatus').textContent='Copied locally. No message sent.';}
 catch(e){by('emergencyCoords').focus();by('emergencyCoords').select();by('emergencyStatus').textContent='Select and copy manually.';}
};
window.addEventListener('pagehide',clearEmergency);
function updateNetwork(){by('networkStatus').textContent=navigator.onLine?'Network on':'Offline · maps not downloaded';}
window.addEventListener('online',updateNetwork);window.addEventListener('offline',updateNetwork);updateNetwork();

function gpsAllowed(){return window.isSecureContext && !!navigator.geolocation && (document.permissionsPolicy?.allowsFeature('geolocation') ?? document.featurePolicy?.allowsFeature('geolocation') ?? true);}
function gpsStatus(t){by('gpsStatus').textContent=t;}
// Private trip clock: monotonic time, manual pauses, no background persistence.
let tripStart=null, activeSince=null, activeMs=0, tripEnd=null, tripLeg='outbound', segment=0;
function tripClock(now=performance.now()){
 const total=tripStart===null?0:Math.max(0,(tripEnd??now)-tripStart);
 const active=activeMs+(activeSince===null?0:Math.max(0,now-activeSince));
 return {total,active,pause:Math.max(0,total-active)};
}
function duration(ms){const s=Math.floor(ms/1000);return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(v=>String(v).padStart(2,'0')).join(':');}
function updateTrip(){
 const t=tripClock();
 by('tripTime').textContent='Active '+duration(t.active)+' · Paused '+duration(t.pause)+' · Total '+duration(t.total)+' · '+(tripStart===null?'Ready':tripEnd!==null?'Finished':activeSince===null?(gpsWatch!==null?'Waiting for GPS':'Paused'):tripLeg);
 by('gpsPause').disabled=gpsWatch===null&&kwGpsRetryTimer===null;
 by('gpsResume').disabled=gpsWatch!==null||tripStart===null||tripEnd!==null;
 by('gpsReturn').disabled=tripStart===null||tripEnd!==null||tripLeg==='returning';
 by('gpsStop').disabled=tripStart===null||tripEnd!==null;
 by('gpsStart').disabled=!gpsAllowed()||tripStart!==null;by('quickStart').textContent=tripStart===null?(selectedDestination?'▶ Plan route':'▶ Start recording'):tripEnd!==null?'Trip finished':gpsWatch!==null?(activeSince===null?'Waiting for GPS…':'● Recording'):'▶ Resume trip';
}

// Opt-in reload recovery in this browser tab; never sent to the server.
const recoveryKey='kurdway-trip-recovery-v1';
const recoveryMaxAge=24*60*60*1000;
function recoveryStatus(message){const el=by('gpsRecoveryStatus');if(el)el.textContent=message;}
function saveRecovery(){
 if(!by('gpsRecovery')?.checked||tripStart===null||!gpsPoints.length)return;
 try{const t=tripClock();sessionStorage.setItem(recoveryKey,JSON.stringify({version:1,saved:Date.now(),points:gpsPoints,total:t.total,active:t.active,finished:tripEnd!==null,leg:tripLeg,segment}));recoveryStatus('Recovery copy saved in this tab. Export for permanent storage.');}
 catch(e){recoveryStatus('Recovery storage unavailable. Export your track before leaving.');}
}
function removeRecovery(){try{sessionStorage.removeItem(recoveryKey);recoveryStatus('Recovery copy removed.');}catch(e){recoveryStatus('Could not remove recovery copy. Clear browser site data.');}}
function restoreRecovery(){
 try{
 const raw=sessionStorage.getItem(recoveryKey);if(!raw)return;
 if(raw.length>2500000)throw Error('size');
 const d=JSON.parse(raw);
 if(d.version!==1||!Number.isFinite(d.saved)||d.saved>Date.now()||Date.now()-d.saved>recoveryMaxAge||!Array.isArray(d.points)||!d.points.length||d.points.length>GPS_LIMIT||!Number.isFinite(d.total)||d.total<0||d.total>recoveryMaxAge||!Number.isFinite(d.active)||d.active<0||d.active>d.total||!Number.isInteger(d.segment)||d.segment<0||d.segment>100000||!['outbound','returning'].includes(d.leg)||typeof d.finished!=='boolean'||!d.points.every(p=>p&&Number.isFinite(p.latitude)&&Math.abs(p.latitude)<=90&&Number.isFinite(p.longitude)&&Math.abs(p.longitude)<=180&&Number.isFinite(p.accuracy)&&p.accuracy>=0&&Number.isFinite(p.time)&&p.time>=0&&p.time<=d.saved&&Number.isInteger(p.segment)&&p.segment>=0&&p.segment<=d.segment&&['outbound','returning'].includes(p.leg)))throw Error('invalid');
 gpsPoints=d.points;tripStart=performance.now()-d.total;activeMs=d.active;activeSince=null;tripEnd=d.finished?performance.now():null;tripLeg=d.leg;segment=d.segment;by('gpsRecovery').checked=true;by('gpsExport').disabled=false;
 gpsStatus(d.finished?'Saved finished trip restored.':'Saved trip restored paused. Tap Resume to continue.');
 recoveryStatus('Recovery copy restored. GPS recording is not automatically restarted.');updateTrip();
 }catch(e){removeRecovery();recoveryStatus('No valid recovery copy available.');}
}
if(by('gpsRecovery'))by('gpsRecovery').onchange=()=>{if(by('gpsRecovery').checked)saveRecovery();else removeRecovery();};

function freezeClock(){if(activeSince!==null){activeMs+=Math.max(0,performance.now()-activeSince);activeSince=null;}}

// KURDWAY V12.3 GPS RECOVERY

let kwGpsRetryTimer = null;
let kwGpsRetryCount = 0;

function kwCancelGpsRetry(){
    if(kwGpsRetryTimer !== null){
        clearTimeout(kwGpsRetryTimer);
        kwGpsRetryTimer = null;
    }
}

function kwRecoverGPS(){

    releaseWatch();
    freezeClock();
    updateTrip();
    saveRecovery();

    if(
        tripStart === null ||
        tripEnd !== null ||
        document.hidden ||
        !gpsAllowed()
    ) return;

    if(kwGpsRetryCount >= 3){
        gpsStatus(
            'GPS signal unavailable. Tap Resume to retry.'
        );
        return;
    }

    const delay = 3000 * Math.pow(2,kwGpsRetryCount);

    kwGpsRetryCount++;

    gpsStatus(
        'GPS signal lost. Reconnecting in ' +
        (delay/1000) + ' seconds...'
    );

    kwGpsRetryTimer = setTimeout(()=>{

        kwGpsRetryTimer = null;

        if(
            tripStart !== null &&
            tripEnd === null &&
            !document.hidden &&
            gpsAllowed() &&
            gpsWatch === null
        ){
            segment++;
            beginWatch();
        }

    },delay);
    updateTrip();
}


// KURDWAY V13 PHASE INTEGRATION

let kwNavigation = null;
let kwPendingNavigation = null;

function kwRenderNavigation(){

    let panel=document.getElementById('kw-navigation-phase');

    if(!panel){

        panel=document.createElement('div');
        panel.id='kw-navigation-phase';
        panel.setAttribute('role','status');

        Object.assign(panel.style,{
            padding:'10px',
            fontWeight:'600',
            borderRadius:'10px'
        });

        document.getElementById('gpsStatus').after(panel);
    }

    panel.hidden=!kwNavigation;

    if(!kwNavigation)return;

    const state=kwNavigation.status();

    const labels={
        en:{
            access:'Access to trailhead',
            ascent:'Ascent',
            return:'Return',
            complete:'Arrival recorded'
        },
        ckb:{
            access:'بەرەو دەستپێکی ڕێڕەو',
            ascent:'سەرکەوتن',
            return:'گەڕانەوە',
            complete:'گەیشتن تۆمار کرا'
        },
        ku:{
            access:'Ber bi destpêka rê ve',
            ascent:'Hilkişîn',
            return:'Vegera',
            complete:'Gihîştin hat tomarkirin'
        }
    };

    const colors={
        access:'#2878db',
        ascent:'#248344',
        return:'#b86e13',
        complete:'#248344'
    };

    const lang=by('language').value;
    const t=labels[lang==='kmr'?'ku':lang]||labels.en;
    const copy=kwStageText();
    const current=kwNavigation.active;
    panel.dir=lang==='ckb'?'rtl':'ltr';
    panel.textContent=t[state.phase]+(
        state.stopped?' · '+copy[5]:state.paused?' · '+copy[4]:''
    );
    if(current && !state.completed){
        panel.append(' · '+(current.distance_m/1000).toFixed(2)+' km');
        if(current.duration_s)panel.append(' · ≈'+Math.ceil(current.duration_s/60)+' min');
    }
    if(kwNavigation.pending && !state.paused && !state.stopped){
        const nav=kwNavigation;
        const button=document.createElement('button');
        button.type='button';
        button.id='kw-confirm-stage';
        button.textContent=copy[nav.pending==='ascent'?0:1];
        button.disabled=!!nav.controller;
        button.onclick=()=>kwStartStage(nav,nav.arrival);
        panel.append(button);
    }

    panel.dataset.phase=state.phase;
    panel.style.borderLeft='4px solid '+colors[state.phase];
}

window.addEventListener('kurdway:gps-fix',e=>{

    if(
        !kwNavigation ||
        tripStart===null ||
        tripEnd!==null ||
        gpsWatch===null
    )return;

    if(kwNavigation.paused){
        kwNavigation.resume();
    }

    const previous=kwNavigation.pending;
    kwNavigation.update(e.detail);
    if(!previous && kwNavigation.pending)openPanel('gpsPanel');
    kwRenderNavigation();
});

window.addEventListener('kurdway:gps-stop',()=>{

    kwPendingNavigation?.stop();
    kwPendingNavigation=null;

    if(kwNavigation){
        kwNavigation.stop();
        kwRenderNavigation();
    }
});

window.addEventListener('kurdway:clear-mountain-access',()=>{

    kwPendingNavigation?.stop();
    kwPendingNavigation=null;

    if(kwNavigation){
        kwNavigation.stop();
        kwNavigation=null;
        kwRenderNavigation();
    }
});



// KURDWAY V14 LIVE PANEL

let kwLiveTrip = null;

// KURDWAY V14 SMART ETA

let kwETA=null;

function kwETAReset(){

    if(kwETA)kwETA.reset();

    document.getElementById(
        'kw-navigation-eta'
    )?.remove();
}

function kwETARender(result){

    document.getElementById(
        'kw-navigation-eta'
    )?.remove();

    if(result?.status!=='estimated')return;

    const panel=document.getElementById(
        'kw-live-navigation'
    );

    if(!panel ||
       panel.dataset.status!=='on_route')return;

    const section=document.createElement('div');

    section.id='kw-navigation-eta';
    section.dataset.remainingSeconds=
        String(result.remaining_s);

    Object.assign(section.style,{
        marginTop:'10px',
        paddingTop:'10px',
        borderTop:'1px solid currentColor'
    });

    const language=by('language').value;

    const labels={
        en:[
            'Estimated time to stage end',
            'Estimated arrival',
            'Measured progress speed'
        ],
        ckb:[
            'کاتی خەمڵێنراوی ماوە',
            'کاتی خەمڵێنراوی گەیشتن',
            'خێرایی پێشکەوتن'
        ],
        ku:[
            'Dema mayî ya texmînî',
            'Dema gihîştinê ya texmînî',
            'Leza pêşveçûnê'
        ]
    };

    const t=labels[language]||labels.en;

    const minutes=Math.ceil(
        result.remaining_s/60
    );

    const arrival=new Date(
        result.arrival_at
    ).toLocaleTimeString([],{
        hour:'2-digit',
        minute:'2-digit'
    });

    const values=[
        Math.floor(minutes/60)+' h '+
            minutes%60+' min',
        arrival,
        result.speed_kmh.toFixed(1)+' km/h'
    ];

    for(let i=0;i<t.length;i++){

        const row=document.createElement('p');
        const value=document.createElement('strong');

        row.textContent=t[i]+': ';
        value.textContent=values[i];

        row.append(value);
        section.append(row);
    }

    panel.append(section);
}



function kwLiveClear(){
    kwETAReset();
    kwETA=null;
    kwLiveTrip=null;
    document.getElementById('kw-live-navigation')?.remove();
}

function kwCreateElevation(profile){
    try{
        const Motor=window.KurdwayElevationNavigation;
        if(!profile || typeof Motor!=='function')return null;
        return new Motor(profile);
    }catch(error){
        return null;
    }
}

function kwElevationRender(panel,result){
    const phase=kwLiveTrip?.phase;
    const motor=kwLiveTrip?.elevation?.[phase];

    const labels={
        en:[
            'Estimated route elevation',
            'Remaining ascent',
            'Remaining descent',
            'Elevation unavailable',
            'Source'
        ],
        ckb:[
            'بەرزی خەمڵێنراوی ڕێڕەو',
            'بەرزبوونەوەی ماوە',
            'دابەزینی ماوە',
            'زانیاری بەرزی بەردەست نییە',
            'سەرچاوە'
        ],
        ku:[
            'Bilindahiya texmînî ya rê',
            'Hilkişîna mayî',
            'Daketina mayî',
            'Agahiyên bilindahiyê tune ne',
            'Çavkanî'
        ]
    };

    const t=labels[by('language').value]||labels.en;
    const section=document.createElement('section');
    section.id='kw-live-elevation';

    let value=null;

    try{
        value=motor?.update(result);
    }catch(error){
        value=null;
    }

    function add(text){
        const p=document.createElement('p');
        p.textContent=text;
        section.append(p);
    }

    if(value?.status==='available'){
        add(t[0]+': '+value.elevation_m+' m');
        add(t[1]+': '+value.remaining_ascent_m+' m');
        add(t[2]+': '+value.remaining_descent_m+' m');
        add(t[4]+': '+value.source);
        section.dataset.status='available';
    }else{
        add(t[3]);
        section.dataset.status='unavailable';
    }

    panel.append(section);
}

function kwLiveRender(result){
    if(result.status!=='on_route')kwETAReset();

    let panel=document.getElementById('kw-live-navigation');

    if(!panel){

        panel=document.createElement('section');
        panel.id='kw-live-navigation';

        Object.assign(panel.style,{
            padding:'10px',
            borderRadius:'12px',
            border:'1px solid currentColor',
            marginTop:'8px'
        });

        by('routeStatus').after(panel);
    }

    const language=by('language').value;

    const labels={
        en:[
            'Remaining distance',
            'Route progress',
            'GPS position uncertain',
            'Possible route deviation',
            'Off route — check your position',
            'Arrival recorded',
            'Waiting for GPS'
        ],
        ckb:[
            'دووری ماوە',
            'پێشکەوتنی ڕێڕەو',
            'شوێنی GPS دڵنیا نییە',
            'لەوانەیە لە ڕێڕەو دەرچووبیت',
            'لە ڕێڕەو دەرچوویت',
            'گەیشتن تۆمار کرا',
            'چاوەڕوانی GPS'
        ],
        ku:[
            'Dûrahiya mayî',
            'Pêşveçûna rê',
            'Cihê GPS ne diyar e',
            'Dibe ku ji rê derketibî',
            'Ji rê derketî — cihê xwe kontrol bike',
            'Gihîştin hat tomarkirin',
            'Li benda GPS'
        ]
    };

    const t=labels[language]||labels.en;

    panel.replaceChildren();
    panel.dataset.status=result.status;

    const heading=document.createElement('strong');
    const detail=document.createElement('p');

    if(result.status==='on_route'){

        heading.textContent=
            t[0]+': '+(result.remaining_m/1000).toFixed(2)+' km';

        detail.textContent=
            t[1]+': '+result.progress_percent+'%';

        const progress=document.createElement('progress');

        progress.max=100;
        progress.value=result.progress_percent;
        progress.style.width='100%';
        progress.setAttribute('aria-label',t[1]);

        panel.append(heading,detail,progress);
        kwElevationRender(panel,result);

    }else{

        heading.textContent=
            result.status==='complete'?t[5]:
            result.status==='off_route'?t[4]:
            result.status==='possible_deviation'?t[3]:
            result.status==='waiting'?t[6]:t[2];

        panel.append(heading);
    }
}

const kwStageCopy={
    en:['Confirm arrival and start hiking','Confirm arrival and calculate return','Checking route…',
        'No matching reviewed route. Check GPS and route availability.','Paused','Stopped'],
    ckb:['گەیشتن پشتڕاست بکەرەوە و پیاسە دەست پێ بکە','گەیشتن پشتڕاست بکەرەوە و ڕێگای گەڕانەوە بژمێرە','پشکنینی ڕێڕەو…',
        'ڕێڕەوی پشتڕاستکراو نەدۆزرایەوە. GPS و بەردەستبوونی ڕێڕەو بپشکنە.','ڕاگیراوە','کۆتایی هات'],
    kmr:['Gihîştinê piştrast bike û dest bi meşê bike','Gihîştinê piştrast bike û rêya vegerê hesab bike','Rê tê kontrolkirin…',
        'Rêya pejirandî nehat dîtin. GPS û hebûna rêyê kontrol bike.','Rawestiyaye','Qediya']
};
function kwStageText(){
    const lang=by('language').value;
    return kwStageCopy[lang==='ku'?'kmr':lang] || kwStageCopy.en;
}

async function kwStartStage(nav,fix){
    const initial=!nav.active;
    const valid=()=>!nav.stopped && !nav.paused && !document.hidden && gpsAllowed() &&
        (initial ? kwPendingNavigation===nav && tripStart===null :
            kwNavigation===nav && gpsWatch!==null && tripEnd===null);
    if(!valid())return;
    gpsStatus(kwStageText()[2]);
    try{
        const pending=nav.calculate(fix);
        kwRenderNavigation();
        const stage=await pending;
        if(!valid())return;
        const engine=new window.KurdwayLiveNavigation(stage.geometry);
        const source=map.getSource('kw-trail-'+stage.stage);
        if(!source)throw Error('Layer unavailable');
        source.setData({type:'Feature',properties:{},geometry:stage.geometry});
        kwLiveClear();
        kwETA=new window.KurdwayNavigationETA();
        kwLiveTrip={engines:{[stage.stage]:engine},
            elevation:{[stage.stage]:kwCreateElevation(stage.elevation_profile)},
            phase:stage.stage,received:0};
        nav.phase=stage.stage;
        nav.active=stage;
        nav.pending=null;
        nav.arrival=null;
        nav.count=0;
        kwPendingNavigation=null;
        kwNavigation=nav;
        kwLiveRender({status:'waiting'});
        if(initial)startGPS();
        else if(stage.stage==='return')startReturn();
        else gpsStatus('');
        kwRenderNavigation();
    }catch{
        if(valid()){
            gpsStatus(kwStageText()[3]);
            if(initial)kwPendingNavigation=null;
            kwRenderNavigation();
        }
    }
}

function kwBeginExpedition(trip,region,id){
    if(tripStart!==null || !gpsAllowed())return;
    kwPendingNavigation?.stop();
    openPanel('gpsPanel');
    gpsStatus(kwStageText()[2]);
    try{
        const nav=new window.KurdwayExpedition(trip,region,id);
        kwPendingNavigation=nav;
        const failed=()=>{
            if(kwPendingNavigation!==nav)return;
            kwPendingNavigation=null;
            gpsStatus(kwStageText()[3]);
        };
        navigator.geolocation.getCurrentPosition(pos=>{
            if(kwPendingNavigation!==nav)return;
            const {longitude,latitude,accuracy}=pos.coords;
            kwStartStage(nav,{longitude,latitude,accuracy,time:pos.timestamp});
        },failed,{enableHighAccuracy:true,maximumAge:0,timeout:15000});
    }catch{
        kwPendingNavigation=null;
        gpsStatus(kwStageText()[3]);
    }
}

window.addEventListener('kurdway:gps-fix',e=>{

    if(!kwLiveTrip || !kwNavigation)return;

    const state=kwNavigation.status();

    if(state.paused || state.stopped ||
       gpsWatch===null || tripEnd!==null)return;

    if(state.phase==='complete'){
        kwLiveRender({status:'complete'});
        return;
    }

    const engine=kwLiveTrip.engines[state.phase];

    if(!engine)return;

    if(kwLiveTrip.phase!==state.phase){
        kwLiveTrip.phase=state.phase;
        engine.reset();
    }

    kwLiveTrip.received=Date.now();

    const result=engine.update(e.detail);

    if(result.status!=='duplicate_fix'){

        kwLiveRender(result);

        if(kwETA){
            const estimate=kwETA.update({
                ...result,
                phase:state.phase,
                paused:state.paused,
                stopped:state.stopped,
                time:e.detail.time
            });

            kwETARender(estimate);
        }
    }
});

window.addEventListener('kurdway:gps-stop',kwLiveClear);

window.addEventListener(
    'kurdway:clear-mountain-access',
    kwLiveClear
);

setInterval(()=>{

    if(!kwLiveTrip || !kwNavigation)return;

    const state=kwNavigation.status();

    if(state.phase==='complete' || state.stopped)return;

    if(
        gpsWatch===null ||
        state.paused ||
        Date.now()-kwLiveTrip.received>10000
    ){
        kwLiveRender({status:'waiting'});
    }

},1000);


function releaseWatch(){
    kwPendingNavigation?.stop();
    kwPendingNavigation=null;
    kwETAReset();
    if(kwNavigation){
        kwNavigation.pause();
        kwRenderNavigation();
    }

    kwCancelGpsRetry();
gpsGeneration++;if(gpsWatch!==null){navigator.geolocation.clearWatch(gpsWatch);gpsWatch=null;}}
function pauseGPS(){releaseWatch();freezeClock();updateTrip();saveRecovery();gpsStatus('Paused. No track points recorded during pause.');}
function stopGPS(){window.dispatchEvent(new Event('kurdway:gps-stop'));releaseWatch();freezeClock();if(tripStart!==null&&tripEnd===null)tripEnd=performance.now();updateTrip();saveRecovery();gpsStatus('Finished. Export or clear to start another hike.');}
function trackFeatures(){
 const groups=new Map();
 for(const p of gpsPoints){if(!groups.has(p.segment))groups.set(p.segment,[]);groups.get(p.segment).push([p.longitude,p.latitude]);}
 return {type:'FeatureCollection',features:[...groups.values()].filter(x=>x.length>1).map(coordinates=>({type:'Feature',properties:{},geometry:{type:'LineString',coordinates}}))};
}
function clearGPS(){
    kwLiveClear();
    kwPendingNavigation=null;
    kwNavigation=null;
    kwRenderNavigation();

 stopGPS();removeRecovery();gpsPoints=[];tripStart=null;tripEnd=null;activeSince=null;activeMs=0;tripLeg='outbound';segment=0;
 if(gpsMarker){gpsMarker.remove();gpsMarker=null;}
 if(ready)map.getSource('kw-track').setData(trackFeatures());
 by('gpsExport').disabled=true;updateTrip();gpsStatus('Local track deleted.');
}
function beginWatch(){
 if(gpsWatch!==null||!gpsAllowed())return;
 const generation=++gpsGeneration;
 gpsStatus('Requesting current location…');
 try{gpsWatch=navigator.geolocation.watchPosition(pos=>{
 if(generation!==gpsGeneration)return;
 const {longitude,latitude,accuracy}=pos.coords;
 if(!Number.isFinite(longitude)||!Number.isFinite(latitude)||Math.abs(latitude)>90||Math.abs(longitude)>180||!Number.isFinite(accuracy)||accuracy<0||!Number.isFinite(pos.timestamp)||Math.abs(Date.now()-pos.timestamp)>30000)return;
 if(gpsPoints.length>=GPS_LIMIT){stopGPS();gpsStatus('Track limit reached. Export and clear.');return;}
 if(activeSince===null)activeSince=performance.now();updateTrip();
 kwGpsRetryCount=0;
 const first=gpsPoints.length===0;
 gpsPoints.push({longitude,latitude,accuracy,time:pos.timestamp,segment,leg:tripLeg});window.dispatchEvent(new CustomEvent('kurdway:gps-fix',{detail:{longitude,latitude,accuracy,time:pos.timestamp}}));saveRecovery();
 by('gpsExport').disabled=false;
 if(ready){try{
 if(!gpsMarker)gpsMarker=new maplibregl.Marker({color:'#1479d2'}).setLngLat([longitude,latitude]).addTo(map);else gpsMarker.setLngLat([longitude,latitude]);
 if(first)map.easeTo({center:[longitude,latitude],zoom:14});
 map.getSource('kw-track').setData(trackFeatures());
 }catch(e){console.warn('Track display unavailable');}}
 gpsStatus(gpsPoints.length+' local fixes · accuracy '+Math.round(accuracy)+' m · '+new Date(pos.timestamp).toLocaleTimeString());

},err=>{
    if(generation!==gpsGeneration)return;

    if(err.code===2 || err.code===3){
        kwRecoverGPS();
        return;
    }

    pauseGPS();
if(!gpsPoints.length){tripStart=null;tripEnd=null;activeMs=0;segment=0;updateTrip();}gpsStatus(err.code===1?'Location permission denied. Allow location for this website in Safari Settings → Websites → Location, then tap Start.':err.code===3?'GPS timed out. Try outdoors or check Mac Location Services, then tap Start or Resume.':'Location unavailable. Check device Location Services and retry.');},{enableHighAccuracy:true,maximumAge:0,timeout:20000});
 updateTrip();
 }catch(e){pauseGPS();gpsStatus('Location could not start.');}
}
function startGPS(){kwGpsRetryCount=0;kwCancelGpsRetry();if(!gpsAllowed()){gpsStatus('GPS unavailable: enable Location Services and use a secure connection.');return;}if(tripStart!==null)return;tripStart=performance.now();tripEnd=null;beginWatch();}
function resumeGPS(){if(tripStart===null||tripEnd!==null||gpsWatch!==null||!gpsAllowed())return;kwCancelGpsRetry();kwGpsRetryCount=0;segment++;beginWatch();}
function startReturn(){if(tripStart===null||tripEnd!==null||tripLeg==='returning')return;tripLeg='returning';segment++;updateTrip();gpsStatus('Return leg selected. This records your trip, not turn-by-turn navigation.');}
function exportGPS(){
 if(!gpsPoints.length)return;
 const t=tripClock();const data={type:'FeatureCollection',trip:{active_ms:Math.round(t.active),elapsed_ms:Math.round(t.total),paused_ms:Math.round(t.pause)},features:gpsPoints.map(p=>({type:'Feature',geometry:{type:'Point',coordinates:[p.longitude,p.latitude]},properties:{accuracy:p.accuracy,time:new Date(p.time).toISOString(),segment:p.segment,leg:p.leg}}))};
 const url=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/geo+json'}));const a=document.createElement('a');a.href=url;a.download='kurdway-private-track.geojson';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
by('quickStart').onclick=()=>{if(tripStart===null&&selectedDestination){const mountainStart=by('profile')?.querySelector('#kw-smart-start-button');if(mountainStart){if(mountainStart.disabled){openPanel('explorePanel');}else{mountainStart.click();}return;}window.dispatchEvent(new CustomEvent('kurdway:navigate-place',{detail:selectedDestination.slice()}));return;}openPanel('gpsPanel');if(!gpsAllowed()){gpsStatus('Location unavailable in this browser. Check Location Services and website permissions.');return;}if(tripStart===null)startGPS();else if(tripEnd!==null)gpsStatus('Trip finished. Export your track before clearing it to start a new trip.');else if(gpsWatch===null)resumeGPS();};by('gpsStart').onclick=startGPS;by('gpsStop').onclick=stopGPS;by('gpsPause').onclick=pauseGPS;by('gpsResume').onclick=resumeGPS;by('gpsReturn').onclick=startReturn;by('gpsClear').onclick=()=>{if(!gpsPoints.length||window.confirm('Delete this private track?'))clearGPS();};by('gpsExport').onclick=exportGPS;
window.addEventListener('pagehide',()=>{if(tripStart!==null&&tripEnd===null)pauseGPS();});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&(gpsWatch!==null||kwGpsRetryTimer!==null))pauseGPS();});
restoreRecovery();setInterval(updateTrip,1000);updateTrip();
const status=t=>by('status').textContent=t;
function name(f){return globalThis.kurdwayAtlasName.label(f.properties,by('language').value,'Unnamed peak');}

// KURDWAY SMART TRAIL PROFILE
async function loadSmartTrailProfile(f, panel){
    const props = f.properties || {};

    const section = document.createElement('section');
    section.id = 'kw-map-trail-profile';
    section.setAttribute('role', 'status');
    section.textContent = 'Checking hiking routes…';
    panel.append(section);

    function add(text){
        const line = document.createElement('p');
        line.textContent = text;
        section.append(line);
    }

    try {
        if(!['iq','ir','tr','sy'].includes(props.region)
            || !/^[0-9]+$/.test(String(props.osm_id || ''))
            || (props.osm_type && props.osm_type !== 'node')){
            section.textContent = 'No documented route available.';
            return;
        }

        const params = new URLSearchParams({
            region: props.region,
            mountain_osm_id: String(props.osm_id)
        });

        const response = await fetch(
            '/api/trails/status?' + params,
            {cache:'no-store', signal:AbortSignal.timeout(10000)}
        );

        if(!response.ok) throw Error('Trail API unavailable');

        const data = await response.json();

        if(!section.isConnected) return;

        section.replaceChildren();

        const title = document.createElement('h3');
        title.textContent = 'Hiking routes';
        section.append(title);

        if(!Array.isArray(data.candidates) || !data.candidates.length){
            add('No documented hiking routes available.');
            return;
        }

        for(const trail of data.candidates){
            add(trail.name);

            if(Number.isFinite(trail.mapped_distance_m)){
                add('Mapped trail: ' +
                    (trail.mapped_distance_m / 1000)
                    .toFixed(2) + ' km');
            }

            add('Trailhead: Not verified');
            add('Return route: Not verified');
            add('Navigation unavailable pending safety review.');

            for(const warning of trail.hazards || []){
                add('Warning: ' + warning);
            }
        }

    }catch(error){
        if(section.isConnected){
            section.textContent =
                'Route information unavailable.';
        }
    }
}


/* KURDWAY PROFILE NAME PROVENANCE V18.9B1 */
function atlasProfileLanguage(p, lang) {

    if (!p || typeof p !== "object") {
        return "Not recorded";
    }

    const engine = globalThis.kurdwayAtlasName;

    const selected = engine.select(p, lang, "");

    if (selected.exact_language && selected.name) {
        return selected.name;
    }

    if (
        selected.name
        && ["ku", "ku-arab", "ku-latn"].includes(
            selected.language
        )
    ) {
        return selected.name
            + " · Kurdish, dialect not confirmed";
    }

    return "Not recorded";
}
/* END KURDWAY PROFILE NAME PROVENANCE */

function showProfile(f){
 selectPlace(f,name(f));
 const p=f.properties, panel=by('profile');
 panel.replaceChildren();
 const h=document.createElement('h2');h.textContent=name(f);panel.append(h);mountainPhoto(panel,p);
 for(const [label,value] of [['Elevation (OSM)',p.ele?String(p.ele).replace(/\\s*m$/i,'')+' m':'Not documented'],['Sorani',atlasProfileLanguage(p,'ckb')],['Kurmanji',atlasProfileLanguage(p,'kmr')],['Coordinates',f.geometry.coordinates.slice().reverse().map(n=>Number(n).toFixed(5)).join(', ')],['Verification','Not field verified']]){
 if(value==='Not recorded')continue;const line=document.createElement('p');line.textContent=label+': '+value;panel.append(line);
 }
 if(/^\d+$/.test(p.osm_id||'')){const a=document.createElement('a');a.href='https://www.openstreetmap.org/node/'+p.osm_id;a.textContent='OpenStreetMap source';a.target='_blank';a.rel='noopener noreferrer';panel.append(a);}
 if(p.description){const d=document.createElement('p');d.textContent=p.description;panel.append(d);}addFavoriteAction(panel,f);addPlanAction(panel,f);panel.hidden=false;by('explorePanel').scrollTop=0;
 const weatherButton=document.createElement('button');weatherButton.textContent='Mountain forecast';
 const weatherResult=document.createElement('div');weatherResult.setAttribute('role','status');
 loadSmartTrailProfile(f,panel);

 // KURDWAY V11 ACCESS RESET
 window.dispatchEvent(
    new Event('kurdway:clear-mountain-access')
 );

 // KURDWAY V11 TRIP PREVIEW
 {
    const empty = {
        type: 'FeatureCollection',
        features: []
    };

    for(const id of [
        'kw-trail-access',
        'kw-trail-ascent',
        'kw-trail-return'
    ]){
        map.getSource(id)?.setData(empty);
    }

    const props = f.properties || {};
    const region = props.region;
    const osmId = String(props.osm_id || '');

    if(
        ['ir','iq','tr','sy'].includes(region)
        && /^[0-9]+$/.test(osmId)
        && (
            props.category === 'mountain'
            || props.natural === 'peak'
        )
    ){

        const section = document.createElement('section');
        section.id = 'kw-v11-trip';
        section.setAttribute('role','status');

        const lang = document.getElementById('language')?.value;

        const labels = {
            en: [
                'Mountain trip',
                'Checking routes...',
                'No reviewed route available',
                'Ascent',
                'Return',
                'Total distance',
                'Route information unavailable'
            ],
            ckb: [
                'گەشتی شاخەوانی',
                'پشکنینی ڕێڕەوەکان...',
                'ڕێڕەوی پشتڕاستکراوە بەردەست نییە',
                'سەرکەوتن',
                'گەڕانەوە',
                'کۆی دووری',
                'زانیاری بەردەست نییە'
            ],
            ku: [
                'Geşta çiyê',
                'Rê tên kontrolkirin...',
                'Rêya pejirandî tune ye',
                'Hilkişîn',
                'Vegerrîn',
                'Dûrahiya giştî',
                'Agahî tune ne'
            ]
        };

        const t = labels[lang] || labels.en;

        const heading = document.createElement('h3');
        heading.textContent = t[0];

        const status = document.createElement('p');
        status.textContent = t[1];

        section.append(heading,status);
        panel.append(section);

        const params = new URLSearchParams({
            region: region,
            mountain_osm_id: osmId
        });

        const validLine = g =>
            g?.type === 'LineString'
            && Array.isArray(g.coordinates)
            && g.coordinates.length >= 2
            && g.coordinates.every(p =>
                Array.isArray(p)
                && Number.isFinite(p[0])
                && Number.isFinite(p[1])
                && Math.abs(p[0]) <= 180
                && Math.abs(p[1]) <= 90
            );

        fetch('/api/trails/status?' + params,{
            cache:'no-store',
            signal:AbortSignal.timeout(15000)
        })
        .then(r => {
            if(!r.ok) throw new Error('Trip API unavailable');
            return r.json();
        })
        .then(data => {

            if(!section.isConnected) return;

            const catalogue = data.mountain_trips;

            const trip = catalogue?.trips?.find(
                r => r.navigation_allowed === true
                && validLine(r.ascent)
                && validLine(r.return)
                && Number.isFinite(r.ascent_m)
                && Number.isFinite(r.return_m)
                && Number.isFinite(r.total_m)
                && r.ascent_m > 0
                && r.return_m > 0
                && r.total_m > 0
            );

            if(
                catalogue?.navigation_allowed !== true
                || !trip
            ){
                status.textContent = t[2];
                return;
            }

            const ascentSource = map.getSource(
                'kw-trail-ascent'
            );

            const returnSource = map.getSource(
                'kw-trail-return'
            );

            if(!ascentSource || !returnSource)
                throw new Error('Map layers unavailable');

            ascentSource.setData({
                type:'Feature',
                geometry:trip.ascent,
                properties:{}
            });

            returnSource.setData({
                type:'Feature',
                geometry:trip.return,
                properties:{}
            });


            // KURDWAY V11 GPS START

            const startButton = panel.querySelector(
                '#kw-smart-start-button'
            );

            const trailhead = trip.trailhead;

            const validTrailhead =
                Array.isArray(trailhead)
                && trailhead.length === 2
                && Number.isFinite(trailhead[0])
                && Number.isFinite(trailhead[1])
                && Math.abs(trailhead[0]) <= 180
                && Math.abs(trailhead[1]) <= 90;

            if(startButton && validTrailhead){

                startButton.disabled = false;
                startButton.style.opacity = '1';

                const note = startButton.parentElement
                    .querySelector('[role="status"]');

                const gpsLabels = {
                    en: 'Start from your current GPS location',
                    ckb: 'دەستپێکردن لە شوێنی ئێستات',
                    ku: 'Ji cihê xwe yê niha dest pê bike'
                };

                if(note)
                    note.textContent =
                        gpsLabels[lang] || gpsLabels.en;

                startButton.onclick = () => {

                    if(!section.isConnected
                       || !startButton.isConnected
                       || startButton.disabled)
                        return;


                    if(tripStart!==null)return;

                    kwBeginExpedition(trip,region,Number(osmId));
                };
            }

            status.textContent =
                t[3] + ': ' +
                (trip.ascent_m/1000).toFixed(2) + ' km · ' +
                t[4] + ': ' +
                (trip.return_m/1000).toFixed(2) + ' km · ' +
                t[5] + ': ' +
                (trip.total_m/1000).toFixed(2) + ' km';

        })
        .catch(() => {
            if(section.isConnected)
                status.textContent = t[6];
        });
    }
 }

 // KURDWAY SMART MOUNTAIN V10
 {
    const props = f.properties || {};
    const region = props.region;
    const osmId = String(props.osm_id || '');

    if (
        ['ir','iq','tr','sy'].includes(region)
        && /^[0-9]+$/.test(osmId)
        && (
            props.category === 'mountain'
            || props.natural === 'peak'
        )
    ) {
        const info = document.createElement('p');
        info.id = 'kw-mountain-coverage';
        info.setAttribute('role','status');

        const labels = {
            en: [
                'Checking mapped trails…',
                'Mapped segments in nearby area',
                'Not verified hiking routes',
                'Trail coverage unavailable'
            ],
            ckb: [
                'پشکنینی ڕێڕەوەکان…',
                'ڕێڕەوە تۆمارکراوەکانی ناوچەکە',
                'ڕێڕەوی پشتڕاستکراوە نین',
                'زانیاری بەردەست نییە'
            ],
            ku: [
                'Rê tên kontrolkirin…',
                'Rêyên tomarkirî li herêmê',
                'Rêyên piştrastkirî nînin',
                'Agahî tune ne'
            ]
        };

        const lang = document.getElementById('language')?.value;
        const t = labels[lang] || labels.en;

        info.textContent = t[0];
        panel.append(info);

        const params = new URLSearchParams({
            region: region,
            mountain_osm_id: osmId
        });

        fetch('/api/trails/status?' + params, {
            cache: 'no-store',
            signal: AbortSignal.timeout(15000)
        })
        .then(r => {
            if(!r.ok) throw new Error('Coverage unavailable');
            return r.json();
        })
        .then(data => {
            if(!info.isConnected) return;

            const c = data.mountain_coverage;

            if(c?.status !== 'available'){
                info.textContent = t[3];
                return;
            }

            info.textContent =
                t[1] + ' (±3 km): ' +
                c.coverage['3'].segments +
                ' · ' + t[2];
        })
        .catch(() => {
            if(info.isConnected)
                info.textContent = t[3];
        });
    }
 }

 panel.append(weatherButton,weatherResult);
 weatherButton.onclick=async()=>{
 weatherButton.disabled=true;weatherResult.textContent='Loading forecast…';
 try{
 const [lon,lat]=f.geometry.coordinates;
 const response=await fetch('/api/weather?'+new URLSearchParams({lat:String(lat),lon:String(lon)}),{cache:'no-store'});
 if(!response.ok)throw Error('Forecast unavailable');
 const data=await response.json();weatherResult.replaceChildren();
 const add=t=>{const p=document.createElement('p');p.textContent=t;weatherResult.append(p);};
 add('MET Norway · model updated '+new Date(data.model_updated_at).toLocaleString());
 add('Forecast only. Summit conditions may differ. Hazard warnings unavailable.');
 const fmt=(v,unit)=>Number.isFinite(v)?v+' '+unit:'Unavailable';
 for(const row of data.forecast){add(new Date(row.time).toLocaleString()+' · '+fmt(row.temperature_c,'°C')+' · Wind '+fmt(row.wind_m_s,'m/s')+' · Gust '+fmt(row.gust_m_s,'m/s')+' · Next hour rain/snow '+fmt(row.precipitation_next_hour_mm,'mm'));}
 }catch(e){weatherResult.textContent='Weather unavailable. Do not assume safe conditions.';}finally{weatherButton.disabled=false;}
 };
}

// Nearby ranking uses only the already-loaded regional catalogue and in-memory location.
let nearbyPosition=null, nearbyGeneration=0, nearbyEnabled=true, nearbyWatch=null, nearbyMarker=null, nearbyCentered=false;
function showNearbyPosition(){if(!ready||!nearbyPosition)return;if(!nearbyMarker)nearbyMarker=new maplibregl.Marker({color:'#1976d2'}).setLngLat(nearbyPosition).addTo(map);else nearbyMarker.setLngLat(nearbyPosition);if(!nearbyCentered){nearbyCentered=true;map.easeTo({center:nearbyPosition,zoom:11});}}
try{nearbyEnabled=localStorage.getItem('kurdway-nearby-enabled')!=='off';}catch(e){}
function nearbyDistance(a,b){
 const r=Math.PI/180,dlat=(b[1]-a[1])*r,dlon=(b[0]-a[0])*r;
 const h=Math.sin(dlat/2)**2+Math.cos(a[1]*r)*Math.cos(b[1]*r)*Math.sin(dlon/2)**2;
 return 12742*Math.asin(Math.sqrt(Math.max(0,Math.min(1,h))));
}
function renderNearby(){
 const out=by('nearbyResults');out.replaceChildren();
 if(!nearbyPosition)return;
 const seen=new Set(), candidates=[];
 for(const f of features){
 const c=f.geometry?.coordinates;
 if(!Array.isArray(c)||c.length!==2||!c.every(Number.isFinite)||Math.abs(c[0])>180||Math.abs(c[1])>90)continue;
 const id=f.properties.osm_id||f.id||c.join(',');
 if(seen.has(id))continue;seen.add(id);
 const km=nearbyDistance(nearbyPosition,c);
 if(km<=100)candidates.push({f,km});
 }
 candidates.sort((a,b)=>a.km-b.km);
 if(ready&&map.getLayer('kw-source-peaks')){for(const f of map.queryRenderedFeatures({layers:['kw-source-peaks']})){const c=f.geometry?.coordinates;if(f.geometry?.type!=='Point'||!c?.every(Number.isFinite))continue;const km=nearbyDistance(nearbyPosition,c),key=c.map(v=>v.toFixed(4)).join(',');if(km<=100&&!seen.has(key)){seen.add(key);candidates.push({f,km,vector:true});}}candidates.sort((a,b)=>a.km-b.km);}
 by('nearbyStatus').textContent=candidates.length?candidates.length+' mapped mountains within 100 km · straight-line distance · incomplete coverage.':'No nearby mountains in the loaded map or regional catalogue. Move or zoom the map.';
 for(const {f,km,vector} of candidates.slice(0,12)){
 const b=document.createElement('button');b.textContent=name(f)+' · '+km.toFixed(1)+' km away';
 b.onclick=()=>{if(vector)showOutdoorFeature(f,'Mountain');else showProfile(f);if(ready)map.flyTo({center:f.geometry.coordinates,zoom:12});};out.append(b);
 }
}
function clearNearby(){nearbyGeneration++;if(nearbyWatch!==null){navigator.geolocation.clearWatch(nearbyWatch);nearbyWatch=null;}nearbyPosition=null;if(nearbyMarker){nearbyMarker.remove();nearbyMarker=null;}nearbyCentered=false;by('nearbyLocate').disabled=false;renderNearby();by('nearbyStatus').textContent='Location cleared.';}
function locateNearby(){
 if(!nearbyEnabled)return;
 if(!gpsAllowed()){by('nearbyStatus').textContent='Location unavailable. Choose a region manually.';return;}
 clearNearby();const gen=++nearbyGeneration;by('nearbyStatus').textContent='Locating…';
 try{nearbyWatch=navigator.geolocation.watchPosition(pos=>{
 if(gen!==nearbyGeneration||!nearbyEnabled)return;
 const {latitude,longitude}=pos.coords;
 if(!Number.isFinite(latitude)||!Number.isFinite(longitude)||Math.abs(latitude)>90||Math.abs(longitude)>180){by('nearbyStatus').textContent='Invalid location.';return;}
 nearbyPosition=[longitude,latitude];showNearbyPosition();renderNearby();
 },()=>{if(gen===nearbyGeneration){clearNearby();by('nearbyStatus').textContent='Location unavailable. Check permission or choose a region manually.';}},{maximumAge:60000,timeout:15000,enableHighAccuracy:false});}catch(e){clearNearby();by('nearbyStatus').textContent='Location unavailable.';}
}
function setNearbyEnabled(enabled){
 nearbyEnabled=enabled;try{localStorage.setItem('kurdway-nearby-enabled',enabled?'on':'off');}catch(e){}
 by('nearbyLocate').textContent=enabled?'GPS ON · Turn off':'GPS OFF · Turn on';
 by('nearbyLocate').setAttribute('aria-pressed',String(enabled));
 if(enabled){locateNearby();}else{clearNearby();if(gpsWatch!==null||kwGpsRetryTimer!==null)pauseGPS();by('nearbyStatus').textContent='GPS off. Choose a region manually.';}
 updateTrip();
}
by('nearbyLocate').onclick=()=>setNearbyEnabled(!nearbyEnabled);
window.addEventListener('pagehide',clearNearby);
window.addEventListener('pageshow',e=>{if(e.persisted&&nearbyEnabled)locateNearby();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)clearNearby();else if(nearbyEnabled)locateNearby();});
setNearbyEnabled(nearbyEnabled);

function render(){showNearbyPosition();renderNearby();const q=by('search').value.trim().normalize('NFC').toLocaleLowerCase(),region=by('region').value;const list=features.filter(f=>(region==='all'||f.properties.region===region)&&Object.entries(f.properties).some(([k,v])=>(k.startsWith('name')||k==='alt_name')&&String(v).normalize('NFC').toLocaleLowerCase().includes(q)));by('count').textContent=list.length+' regional records · not field verified';by('peaks').replaceChildren();for(const f of list.slice(0,60)){const b=document.createElement('button');b.textContent=name(f);const s=document.createElement('small');s.textContent=(f.properties.ele?f.properties.ele+' · ':'')+'OSM · '+f.properties.region;b.append(s);b.onclick=()=>{showProfile(f);if(!ready)return;map.flyTo({center:f.geometry.coordinates,zoom:12,pitch:map.getTerrain()?55:0});};by('peaks').append(b);}if(ready){map.getSource('peaks').setData({type:'FeatureCollection',features:[...new Map(list.map(f=>[f.properties.osm_id||f.id,f])).values()].map(f=>({type:'Feature',geometry:f.geometry,properties:{...f.properties,kw_atlas_label:name(f)}}))});map.setLayoutProperty('peak-labels','text-field',['get','kw_atlas_label']);}}
function language(){const l=by('language').value;document.documentElement.lang=l;document.documentElement.dir=l==='ckb'?'rtl':'ltr';['heading','searchLabel','regionLabel','import'].forEach((id,i)=>by(id).textContent=words[l][i]);const nav={en:['Explore','Maps','GPS'],ckb:['گەڕان','نەخشە','GPS'],ku:['Keşif','Nexşe','GPS']};['openExplore','openLayers','openGPS'].forEach((id,i)=>by(id).textContent=nav[l][i]);try{localStorage.setItem('kurdway-language',l);}catch(e){}render();}
try{const l=localStorage.getItem('kurdway-language');if(words[l])by('language').value=l;}catch(e){}
by('language').onchange=language;by('search').oninput=()=>{openPanel('explorePanel');render();};by('region').onchange=render;
for(const id of ['terrain','reset','relief'])by(id).disabled=true;
try{if(window.maplibregl){try{maplibregl.setRTLTextPlugin('https://unpkg.com/@mapbox/mapbox-gl-rtl-text@0.3.0/dist/mapbox-gl-rtl-text.js',false).catch(e=>status('RTL text plugin failed: '+e.message));}catch(e){status('RTL text plugin unavailable: '+e.message);}map=new maplibregl.Map({container:'mountainmap',style:'https://tiles.openfreemap.org/styles/liberty',center:[43.5,36.4],zoom:6,maxPitch:70});fitMap();map.addControl(new maplibregl.NavigationControl());map.addControl(new maplibregl.ScaleControl());map.on('error',e=>{if(topoActive&&(e.sourceId==='kw-contours'||String(e.error?.message||'').includes('dem-contour'))){topoFailure();return;}const message=e.error?.message||'Unknown map resource error';console.error('KURDWAY map:',message);status('Map error: '+message);});map.on('load',()=>{try{map.addSource('elevation',{type:'raster-dem',tiles:['https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:15,attribution:'Elevation: AWS Terrain Tiles / Mapzen'});map.addLayer({id:'kw-hillshade',type:'hillshade',source:'elevation',layout:{visibility:'none'},paint:{'hillshade-exaggeration':0.45}} ,map.getStyle().layers.find(l=>l.type==='symbol')?.id);map.addSource('peaks',{type:'geojson',data:{type:'FeatureCollection',features:[]},cluster:true,clusterMaxZoom:7,clusterRadius:30});
 const canvas=document.createElement('canvas');canvas.width=32;canvas.height=32;const ctx=canvas.getContext('2d');ctx.beginPath();ctx.moveTo(16,3);ctx.lineTo(30,28);ctx.lineTo(2,28);ctx.closePath();ctx.fillStyle='#b96825';ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.stroke();ctx.beginPath();ctx.moveTo(16,8);ctx.lineTo(21,17);ctx.lineTo(16,14);ctx.lineTo(11,17);ctx.closePath();ctx.fillStyle='#fff';ctx.fill();map.addImage('kw-mountain',ctx.getImageData(0,0,32,32),{pixelRatio:1});
 map.addLayer({id:'peak-clusters',type:'circle',source:'peaks',filter:['has','point_count'],paint:{'circle-color':'#22533e','circle-radius':['step',['get','point_count'],17,50,23,200,29],'circle-stroke-color':'#fff','circle-stroke-width':2}});
 map.addLayer({id:'cluster-count',type:'symbol',source:'peaks',filter:['has','point_count'],layout:{'text-field':['to-string',['get','point_count']],'text-size':12},paint:{'text-color':'#fff'}});
 map.on('click','peak-clusters',async e=>{const f=e.features[0];try{const zoom=await map.getSource('peaks').getClusterExpansionZoom(f.properties.cluster_id);map.easeTo({center:f.geometry.coordinates,zoom});}catch(err){status('Cluster zoom unavailable: '+err.message);}});
 map.addLayer({id:'peak-fallback',type:'circle',source:'peaks',filter:['!', ['has','point_count']],paint:{'circle-radius':10,'circle-color':'#b96825','circle-opacity':0,'circle-stroke-opacity':0}});map.addLayer({id:'peak-dots',type:'symbol',source:'peaks',filter:['!', ['has','point_count']],layout:{'icon-image':'kw-mountain','icon-size':1.2,'icon-allow-overlap':true}});map.on('click','peak-fallback',e=>{openPanel('explorePanel');showProfile(e.features[0]);});map.on('click','peak-dots',e=>{const f=e.features[0];openPanel('explorePanel');showProfile(f);const div=document.createElement('div');div.textContent=name(f)+' — '+(f.properties.ele||'Elevation unknown')+' · OSM, unverified';new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(div).addTo(map);});map.addLayer({id:'peak-labels',type:'symbol',source:'peaks',filter:['!', ['has','point_count']],minzoom:7,layout:{'text-field':['get','name'],'text-size':14,'text-offset':[0,1.2],'text-anchor':'top'},paint:{'text-color':'#233d32','text-halo-color':'#fff','text-halo-width':1.5}});map.addSource('kw-track',{type:'geojson',data:{type:'FeatureCollection',features:[]}});map.addLayer({id:'kw-track-line',type:'line',source:'kw-track',paint:{'line-color':'#1479d2','line-width':4}});updateTrip(); if(!gpsAllowed())gpsStatus('GPS unavailable in this preview. A secure context and permission are required.');ready=true;try{addOutdoorDetails();applyActivity();}catch(e){console.warn('Outdoor detail layers unavailable',e);}fitMap();map.getSource('kw-track').setData(trackFeatures());updateTrip();for(const id of ['terrain','reset','relief'])by(id).disabled=false;render();status('Online vector map ready. Select 3D to enable elevation terrain.');window.dispatchEvent(new Event('kurdway:map-ready'));map.once('idle',()=>{const visible=map.queryRenderedFeatures({layers:['peak-clusters','peak-fallback']}).length;status('Visible mountain markers/groups: '+visible+' · '+features.length+' catalogue records.');});}catch(e){ready=false;updateTrip();for(const id of ['terrain','reset','relief'])by(id).disabled=true;status('Map setup failed: '+e.message);by('status').closest('details').open=true;}});}else status('MapLibre library did not load. Use the original map.');}catch(e){status('Map initialization failed: '+e.message);}
setTimeout(()=>{if(!ready)status('3D map did not become ready. Check WebGL and network, or open the original map.');},20000);
// Vector contours are generated from elevation tiles, never from enlarged map images.
const contourLayers=['kw-contour-lines','kw-contour-labels'];
let contourDem=null;
function hideTopo(){topoActive=false;for(const id of contourLayers){if(map?.getLayer(id))map.setLayoutProperty(id,'visibility','none');}}
function topoFailure(){hideTopo();fitMap();status('Elevation contours unavailable. Vector basemap remains available; contour coverage is not guaranteed.');}
function showTopo(){
 if(!ready||!map){status('Map is not ready. Use the original map link in Map information.');return;}
 try{
  map.stop();map.setTerrain(null);map.setLayoutProperty('kw-hillshade','visibility','visible');
  map.easeTo({pitch:0,bearing:0});fitMap();
  if(!window.mlcontour){topoFailure();return;}
  if(!contourDem){const dem=new window.mlcontour.DemSource({url:'https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png',encoding:'terrarium',maxzoom:13,worker:true,cacheSize:32,timeoutMs:10000});dem.setupMaplibre(maplibregl);contourDem=dem;}
  if(!map.getSource('kw-contours'))map.addSource('kw-contours',{type:'vector',tiles:[contourDem.contourProtocolUrl({thresholds:{9:[200,1000],11:[100,500],13:[50,250],15:[20,100]},contourLayer:'contours',elevationKey:'ele',levelKey:'level'})],minzoom:9,maxzoom:15,attribution:'Elevation: AWS Terrain Tiles / Mapzen; derived contours (estimated)'});
  const before=map.getStyle().layers.find(l=>l.type==='symbol'&&!l.id.startsWith('kw-'))?.id||'peak-clusters';
  if(!map.getLayer('kw-contour-lines'))map.addLayer({id:'kw-contour-lines',type:'line',source:'kw-contours','source-layer':'contours',minzoom:9,paint:{'line-color':'#976438','line-opacity':0.8,'line-width':['match',['get','level'],1,1.3,0.65]}},before);
  // Reuse a font already supplied by the basemap; omit labels if no suitable font exists.
  const font=map.getStyle().layers.find(l=>l.type==='symbol'&&Array.isArray(l.layout?.['text-font'])&&l.layout['text-font'].every(x=>typeof x==='string'))?.layout['text-font'];
  if(font&&!map.getLayer('kw-contour-labels'))map.addLayer({id:'kw-contour-labels',type:'symbol',source:'kw-contours','source-layer':'contours',minzoom:11,filter:['>', ['get','level'],0],layout:{'symbol-placement':'line','text-size':11,'text-font':font,'text-field':['concat',['to-string',['get','ele']],' m']},paint:{'text-color':'#80522e','text-halo-color':'#fff','text-halo-width':1}},'peak-clusters');
  topoActive=true;for(const id of contourLayers)if(map.getLayer(id))map.setLayoutProperty(id,'visibility','visible');
  status('Outdoor 2D · vector map + estimated contours at zoom 9 and above. Zoom changes rendering, not underlying terrain accuracy. Online only.');
 }catch(e){console.warn('Contour setup failed',e);topoFailure();}
}
by('flat').onclick=showTopo;
by('terrain').onclick=()=>{try{hideTopo();map.setTerrain({source:'elevation',exaggeration:1});map.setLayoutProperty('kw-hillshade','visibility','visible');const c=map.getCenter();map.flyTo({center:map.getZoom()<10?[44.86,36.73]:[c.lng,c.lat],pitch:65,bearing:25,zoom:Math.max(map.getZoom(),11)});status('3D terrain requested; checking elevation data…');map.once('idle',()=>{if(!map.getTerrain())return;const h=map.queryTerrainElevation(map.getCenter());status(Number.isFinite(h)?'3D elevation available at map center: '+Math.round(h)+' m (DEM estimate).':'Elevation unavailable at map center.');});}catch(e){status('3D error: '+e.message);}};
by('relief').onclick=()=>{hideTopo();map.setTerrain(null);map.setLayoutProperty('kw-hillshade','visibility','visible');map.easeTo({pitch:0,bearing:0});status('Terrain relief enabled; contour lines are not included.');};
by('fullscreen').onclick=()=>{const panel=by('mountainmap');if(document.fullscreenElement){document.exitFullscreen();}else if(panel.requestFullscreen){panel.requestFullscreen().catch(()=>status('Fullscreen unavailable.'));}else if(panel.webkitRequestFullscreen){panel.webkitRequestFullscreen();}else{status('Fullscreen unavailable in this browser.');}};
by('reset').onclick=()=>map.flyTo({center:[43.5,36.4],zoom:6,pitch:0,bearing:0});
// Only public geographic catalogue data is saved. No tracks, accounts or weather.
const CATALOGUE_CACHE='kurdway-public-catalogue-v1';
const CATALOGUE_KEY='/api/geography/peaks';
const CATALOGUE_MAX=16*1024*1024;
function validateCatalogue(data){
 if(data?.type!=='FeatureCollection'||!Array.isArray(data.features)||data.features.length>10000)throw Error('Invalid catalogue');
 if(!data.features.every(f=>f?.type==='Feature'&&f.geometry?.type==='Point'&&Array.isArray(f.geometry.coordinates)&&f.geometry.coordinates.length===2&&f.geometry.coordinates.every(Number.isFinite)&&Math.abs(f.geometry.coordinates[0])<=180&&Math.abs(f.geometry.coordinates[1])<=90&&f.properties&&typeof f.properties==='object'&&!Array.isArray(f.properties)))throw Error('Invalid geographic record');
 return data;
}
async function readCatalogue(response){
 const raw=await response.text();
 if(new Blob([raw]).size>CATALOGUE_MAX)throw Error('Catalogue too large');
 return validateCatalogue(JSON.parse(raw));
}
function displayCatalogue(data,label){
 features=data.features;render();
 by('catalogueStatus').textContent=features.length+' OSM records · '+label+' · approximate regions, unverified. No offline map tiles.';
}
async function savedCatalogue(){
 if(!('caches' in window))throw Error('Local storage unavailable');
 const cache=await caches.open(CATALOGUE_CACHE);
 const response=await cache.match(CATALOGUE_KEY);
 if(!response)throw Error('No saved catalogue');
 const data=await readCatalogue(response);
 displayCatalogue(data,'saved '+(response.headers.get('X-Kurdway-Saved')||'date unknown'));
}
async function loadCatalogue(save=false){
 if(busy)return;
 busy=true;by('import').disabled=true;by('saveCatalogue').disabled=true;by('deleteCatalogue').disabled=true;
 try{
 const response=await fetch(CATALOGUE_KEY,{cache:'no-store',credentials:'omit',redirect:'error',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(15000):undefined});
 if(!response.ok)throw Error('HTTP '+response.status);
 const data=await readCatalogue(response);
 displayCatalogue(data,'online catalogue');
 if(save){
 if(!data.features.length)throw Error('Empty catalogue not saved');
 if(!('caches' in window))throw Error('Local storage unavailable');
 const cache=await caches.open(CATALOGUE_CACHE);
 const stamp=new Date().toISOString();
 await cache.put(CATALOGUE_KEY,new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json','X-Kurdway-Saved':stamp}}));
 displayCatalogue(data,'saved '+stamp);
 }
 }catch(e){
 if(save){by('catalogueStatus').textContent='Save failed. Existing saved data not deliberately deleted. '+e.message;}
 else{try{await savedCatalogue();}catch(err){by('catalogueStatus').textContent='Catalogue unavailable. No usable saved data.';}}
 }finally{busy=false;by('import').disabled=false;by('saveCatalogue').disabled=false;by('deleteCatalogue').disabled=false;}
}
by('import').onclick=()=>loadCatalogue(false);
by('saveCatalogue').onclick=()=>loadCatalogue(true);
by('deleteCatalogue').onclick=async()=>{
 if(busy)return;
 busy=true;by('import').disabled=true;by('saveCatalogue').disabled=true;by('deleteCatalogue').disabled=true;
 try{if('caches' in window)await caches.delete(CATALOGUE_CACHE);features=[];by('profile').hidden=true;render();by('catalogueStatus').textContent='Saved catalogue deleted. Refresh to load online data.';}
 catch(e){by('catalogueStatus').textContent='Deletion failed. Try again.';}
 finally{busy=false;by('import').disabled=false;by('saveCatalogue').disabled=false;by('deleteCatalogue').disabled=false;}
};
language();
loadCatalogue(false);

// V54.3 Destination handoff: mapped point only, not an established trailhead.
(()=>{const p=new URLSearchParams(location.search);if(!p.has('lat')||!p.has('lon'))return;const lat=Number(p.get('lat')),lon=Number(p.get('lon'));if(!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>90||Math.abs(lon)>180)return;const label=(p.get('q')||'Selected destination').slice(0,100);let attempts=0;const timer=setInterval(()=>{if(++attempts>120){clearInterval(timer);return}if(!ready)return;clearInterval(timer);const f=features.find(f=>Math.abs(f.geometry.coordinates[0]-lon)<0.00001&&Math.abs(f.geometry.coordinates[1]-lat)<0.00001);if(f){openPanel('explorePanel');showProfile(f)}const msg=document.createElement('div');msg.textContent=label+' · mapped destination, not a verified trailhead';new maplibregl.Marker({color:'#202e5c'}).setLngLat([lon,lat]).setPopup(new maplibregl.Popup().setDOMContent(msg)).addTo(map);map.flyTo({center:[lon,lat],zoom:12});},250)})();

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
