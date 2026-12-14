'use strict';
(()=>{
const el=id=>document.getElementById(id);
let points=[],route=null,markers=[],picking=false,request=null,revision=0,destination=null,originGeneration=0;
const msg=s=>el('routeStatus').textContent=s;
const empty=()=>({type:'FeatureCollection',features:[]});
function draw(){
 if(!ready||!map)return;
 if(!map.getSource('kw-planned-route')){
  map.addSource('kw-planned-route',{type:'geojson',data:empty()});
  map.addLayer({id:'kw-planned-route-outline',type:'line',source:'kw-planned-route',paint:{'line-color':'#fff','line-width':9}});
  map.addLayer({id:'kw-planned-route-line',type:'line',source:'kw-planned-route',paint:{'line-color':'#8627c9','line-width':5,'line-opacity':0.9}});
 }
 map.getSource('kw-planned-route').setData(route?{type:'Feature',properties:{},geometry:route.geometry}:empty());
 for(const marker of markers)marker.remove();markers=[];
 points.forEach((p,i)=>{
 const b=document.createElement('span');b.className='trip-waypoint '+(i===0?'trip-start':i===points.length-1?'trip-finish':'trip-via');b.textContent=i===0?'Start':i===points.length-1?'Finish':String(i+1);
 const marker=new maplibregl.Marker({element:b,draggable:true}).setLngLat([p.lon,p.lat]).addTo(map);marker.on('dragend',()=>{const q=marker.getLngLat().wrap();invalidate();points[i]={lat:q.lat,lon:q.lng};refresh();resetEndpoints();if(points.length>=2)el('calculateRoute').click();});markers.push(marker);
 });
}
window.addEventListener('kurdway:plan-place',e=>{
 const c=e.detail;
 if(!Array.isArray(c)||c.length!==2||!c.every(Number.isFinite)||Math.abs(c[0])>180||Math.abs(c[1])>90)return;
 openPanel('planPanel');
 if(points.length>=12){msg('Maximum 12 waypoints');return;}
 resetEndpoints();invalidate();destination=null;points.push({lon:c[0],lat:c[1]});refresh();msg(points.length===1?'Start added. Select your next waypoint.':'Waypoint added. Save or calculate the route.');
});
function refresh(){
 el('followRoute').disabled=!route;el('followRoute').hidden=!route;
 el('routeOriginGPS').hidden=el('routeOriginMap').hidden=!destination;
 el('waypoints').replaceChildren();
 points.forEach((p,i)=>{const li=document.createElement('li');li.textContent=(i===0?'Start':i===points.length-1?'Destination':'Via')+' · '+p.lat.toFixed(5)+', '+p.lon.toFixed(5);for(const [label,action,disabled] of [['↑',()=>{[points[i-1],points[i]]=[points[i],points[i-1]];},i===0],['↓',()=>{[points[i+1],points[i]]=[points[i],points[i+1]];},i===points.length-1],['Remove',()=>points.splice(i,1),false]]){const b=document.createElement('button');b.type='button';b.textContent=label;b.disabled=disabled;b.setAttribute('aria-label',label+' waypoint '+(i+1));b.onclick=()=>{resetEndpoints();invalidate();action();refresh();if(points.length>=2)el('calculateRoute').click();};li.append(b);}el('waypoints').append(li);});
 el('calculateRoute').disabled=points.length<2||!!request;
 el('calculateReturn').hidden=points.length<2;
 el('calculateReturn').disabled=points.length<2||!!request||picking;
 el('undoWaypoint').disabled=!points.length;
 el('exportRoute').disabled=!route;
 draw();
}
window.addEventListener('kurdway:map-ready',draw);

// KURDWAY SMART TRAIL LAYERS
function initSmartTrailLayers(){
    if(!ready || !map) return;

    const layers = [
        ['kw-trail-access', '#267cdb', true],
        ['kw-trail-ascent', '#248344', false],
        ['kw-trail-return', '#df902b', true]
    ];

    for(const [id, color, dashed] of layers){
        if(!map.getSource(id)){
            map.addSource(id, {
                type: 'geojson',
                data: empty()
            });
        }

        if(!map.getLayer(id)){
            const paint = {
                'line-color': color,
                'line-width': 5,
                'line-opacity': 0.95
            };

            if(dashed) paint['line-dasharray'] = [2, 2];

            map.addLayer({
                id,
                source: id,
                type: 'line',
                layout: {
                    'line-cap': 'round',
                    'line-join': 'round'
                },
                paint
            });
        }
    }
}

window.addEventListener(
    'kurdway:map-ready',
    initSmartTrailLayers
);


// KURDWAY V11 ACCESS STATE
let kwAccessTarget = null;

function kwClearAccess(){
    map.getSource('kw-trail-access')?.setData({
        type:'FeatureCollection',
        features:[]
    });
}

window.addEventListener(
    'kurdway:clear-mountain-access',
    ()=>{
        if(kwAccessTarget){
            kwAccessTarget = null;
            endpointGeneration++;
            invalidate();
            resetEndpoints();
            points = [];
            refresh();
        }
        kwClearAccess();
    }
);

function invalidate(){
 kwClearAccess();

 stopVoiceTrip();
 originGeneration++;
 revision++;if(request)request.abort();request=null;route=null;el('routeInstructions').replaceChildren();el('routeElevation').replaceChildren();el('routeElevation').hidden=true;
}

// KURDWAY DESIGN BUILD 1: no automatic GPS permission request.
window.addEventListener('kurdway:destination-from-explore',e=>{
 const p=e.detail;
 if(!p||!validPoint(p)||picking||!startEndpointMode())return;
 endpointGeneration++;invalidate();destination=null;selectedPlan=null;
 kwAccessTarget=null;
 resetEndpoints();
 endpointMode=true;
 points=[];
 refresh();
 if(['walking','hiking','cycling','mtb','running'].includes(p.activity))el('routeActivity').value=p.activity;
 endpointSet('To',{lat:p.lat,lon:p.lon},p.title);
 endpointMsg('Destination selected. Choose a start location or pick it on the map. Route not yet calculated.');
});

window.addEventListener('kurdway:navigate-place',e=>{
 const c=Array.isArray(e.detail)?e.detail:e.detail?.coordinates;
 if(!Array.isArray(c)||c.length!==2||!validPoint({lon:c[0],lat:c[1]})||picking)return;
 if(!startEndpointMode())return;
 endpointGeneration++;invalidate();destination=null;selectedPlan=null;

 kwAccessTarget = e.detail?.kind === 'MountainTrailhead'
    ? c.slice()
    : null;
 // KURDWAY FRESH TRAILHEAD GPS
 if(e.detail?.kind==='MountainTrailhead'){
    resetEndpoints();
    endpointMode=true;
    points=[];
    el('routeActivity').value='hiking';
    refresh();
 }
 if(e.detail?.kind==='Mountain')el('routeActivity').value='hiking';
 openPanel(null);
 endpointSet('To',{lon:c[0],lat:c[1]},e.detail?.title);
 if(!endpointDraft.From){if(gpsAllowed())el('gpsFrom').click();else endpointMsg('Choose a start location or select it on the map.');}
});
function setOrigin(p){const target=destination;if(!target)return;invalidate();points=[p,target];destination=null;refresh();openPanel('planPanel');el('calculateRoute').click();}
el('routeOriginGPS').onclick=()=>{
 if(!destination||!gpsAllowed()){msg('GPS unavailable. Choose a start point on the map.');return;}
 const gen=++originGeneration;msg('Waiting for current GPS position…');
 navigator.geolocation.getCurrentPosition(pos=>{if(gen!==originGeneration)return;const p=window.KurdwayLiveNavigation.routeOrigin(pos);if(!p){msg('GPS accuracy insufficient. Choose start on map.');return;}setOrigin(p);},()=>{if(gen===originGeneration)msg('GPS unavailable. Choose start on map.');},{enableHighAccuracy:true,maximumAge:0,timeout:15000});
};
el('routeOriginMap').onclick=()=>{if(!destination||picking||!ready)return;originGeneration++;picking=true;openPanel(null);map.getCanvas().style.cursor='crosshair';const cancel=()=>{picking=false;map.getCanvas().style.cursor='';map.off('click',choose);document.removeEventListener('keydown',key);};const key=e=>{if(e.key==='Escape'){cancel();openPanel('planPanel');}};const choose=e=>{cancel();setOrigin({lat:e.lngLat.lat,lon:e.lngLat.wrap().lng});};map.on('click',choose);document.addEventListener('keydown',key);};
el('followRoute').onclick=()=>{if(!route)return;if(tripEnd!==null){openPanel('gpsPanel');gpsStatus('Export and clear the finished recording before starting another.');return;}if(!gpsAllowed()){msg('GPS unavailable. Check location permission.');return;}if(tripStart===null)startGPS();else if(gpsWatch===null)resumeGPS();if(gpsWatch!==null){startVoiceTrip();openPanel(null);}};
el('pickWaypoint').onclick=()=>{
 if(picking)return;
 if(!ready){msg('Map is not ready');return;}
 if(points.length>=12){msg('Maximum 12 waypoints');return;}
 picking=true;openPanel(null);map.getCanvas().style.cursor='crosshair';
 const cancel=()=>{picking=false;window.removeEventListener('pagehide',cancel);map.getCanvas().style.cursor='';map.off('click',choose);document.removeEventListener('keydown',key);};
 const key=e=>{if(e.key==='Escape'){cancel();openPanel('planPanel');}};
 const choose=e=>{if(!picking)return;cancel();invalidate();points.push({lat:e.lngLat.lat,lon:e.lngLat.wrap().lng});refresh();openPanel('planPanel');if(points.length>=2)el('calculateRoute').click();else msg('Select destination.');};
 document.addEventListener('keydown',key);window.addEventListener('pagehide',cancel,{once:true});map.on('click',choose);
};
el('undoWaypoint').onclick=()=>{resetEndpoints();invalidate();destination=null;points.pop();refresh();msg('Waypoint removed.');};
el('clearRoute').onclick=()=>{kwAccessTarget=null;resetEndpoints();invalidate();destination=null;points=[];refresh();msg('Route cleared.');};
el('routeActivity').onchange=()=>{invalidate();refresh();if(points.length>=2)el('calculateRoute').click();else autoEndpoints();};
el('calculateRoute').onclick=async()=>{
 if(points.length<2||request)return;
 destination=null;
 invalidate();el('buildEndpoints').hidden=true;const gen=revision;const ctrl=new AbortController();request=ctrl;refresh();msg('Calculating on local routing engine…');
 const timer=setTimeout(()=>ctrl.abort(),30000);
 try{
 const res=await fetch('/api/routes/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({points,activity:el('routeActivity').value}),signal:ctrl.signal,credentials:'omit',cache:'no-store',redirect:'error'});
 const data=await res.json();
 if(gen!==revision)return;
 if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'Route request failed');
 if(data.verification!=='unverified'||data.geometry?.type!=='MultiLineString'
    ||!Number.isFinite(data.distance_m)||data.distance_m<=0
    ||!Number.isFinite(data.duration_s)||data.duration_s<=0
    ||!Array.isArray(data.instructions)||data.instructions.length>5000
    ||data.instructions.some(step=>typeof step?.instruction!=='string'||!Number.isFinite(step.distance_m)))throw Error('Invalid route response');
 // Apply the same segment and continuity checks before rendering or exporting.
 new window.KurdwayLiveNavigation(data.geometry);

 route=data;refresh();

 // Draw calculated access route separately.
 if(
    kwAccessTarget
    && points.length === 2
    && distance(
        [points[1].lon,points[1].lat],
        kwAccessTarget
    ) < 1
 ){
    const access = map.getSource('kw-trail-access');

    if(access){
        access.setData({
            type:'Feature',
            geometry:data.geometry,
            properties:{
                verification:'unverified',
                role:'trailhead-access'
            }
        });
    }
 }

 msg((data.distance_m/1000).toFixed(2)+' km · '+Math.round(data.duration_s/60)+' min estimated'+(el('routeActivity').value==='running'?' (walking pace)':'')+(Number.isFinite(data.ascent_m)?' · ↑ '+data.ascent_m+' m':'')+(data.endpoint_offsets_m?.end>10?' · Mapped path ends '+data.endpoint_offsets_m.end+' m before/away from destination':'')+' · '+data.source+' · Unverified route. Check access and hazards. Follow map only; no turn-by-turn guidance.');
 for(const step of data.instructions||[]){const li=document.createElement('li');li.textContent=step.instruction+' · '+step.distance_m+' m';el('routeInstructions').append(li);}
 if(ready&&map){const bounds=new maplibregl.LngLatBounds();for(const line of route.geometry.coordinates)for(const p of line)bounds.extend(p);if(!bounds.isEmpty())map.fitBounds(bounds,{padding:70,maxZoom:16});}
 }catch(e){if(gen===revision){msg(e.name==='AbortError'?'Route calculation timed out.':e.message);el('buildEndpoints').hidden=!endpointMode;}}

 finally{
    clearTimeout(timer);

    if(gen===revision){

        request=null;
        refresh();

        // KURDWAY V12 AUTO FOLLOW

        if(
            kwAccessTarget
            && route
            && points.length===2
            && distance(
                [points[1].lon,points[1].lat],
                kwAccessTarget
            )<1
            && gpsAllowed()
            && tripStart===null
            && tripEnd===null
            && gpsWatch===null
        ){
            const follow=el('followRoute');

            if(follow&&!follow.disabled&&!follow.hidden){

                if(
                    kwPendingNavigation &&
                    distance(
                        kwPendingNavigation.trailhead,
                        kwAccessTarget
                    )<1
                ){
                    kwNavigation=kwPendingNavigation.motor;
                    kwLiveActivate(kwPendingNavigation.trip,route.geometry,route.elevation_profile);
                    kwRenderNavigation();
                }

                kwPendingNavigation=null;

                follow.click();

            }
        }
    }
 }

};
el('calculateReturn').onclick=()=>{kwAccessTarget=null;
 if(points.length<2||request||picking)return;
 resetEndpoints();
 selectedPlan=null;
 points=[...points].reverse();
 for(const [field,point] of [['routeFrom',points[0]],['routeTo',points.at(-1)]]){
  el(field).value=point.lat.toFixed(5)+', '+point.lon.toFixed(5);
 }
 endpointMsg('Start and destination swapped. Calculating the opposite direction.');
 el('calculateRoute').click();
};
el('exportRoute').onclick=()=>{
 if(!route)return;
 const segments=route.geometry.coordinates.map((line,i)=>'<trkseg>'+line.map((p,j)=>'<trkpt lat="'+p[1]+'" lon="'+p[0]+'">'+(Number.isFinite(route.heights?.[i]?.[j])?'<ele>'+route.heights[i][j]+'</ele>':'')+'</trkpt>').join('')+'</trkseg>').join('');
 const xml='<?xml version="1.0" encoding="UTF-8"?><gpx version="1.1" creator="KURDWAY" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Unverified KURDWAY track</name>'+segments+'</trk></gpx>';
 const url=URL.createObjectURL(new Blob([xml],{type:'application/gpx+xml'}));const a=document.createElement('a');a.href=url;a.download='kurdway-planned-route.gpx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};

const planKey='kurdway-saved-plans-v1';
const notice=s=>el('planNotice').textContent=s;
let selectedPlan=null;
el('saveOfflineRoute').onclick=()=>{try{if(!confirm('Save this route privately in this browser?'))return;window.KurdwayOfflineRoutes.save(route,el('planName').value);notice('Route saved. Open Offline routes and prepare the page before travel.');}catch(e){notice(e.message);}};
function validPoint(p){return p&&Number.isFinite(p.lat)&&Math.abs(p.lat)<=90&&Number.isFinite(p.lon)&&Math.abs(p.lon)<=180;}
function readPlans(){
 const raw=localStorage.getItem(planKey)||'[]';
 if(raw.length>150000)throw Error('Storage limit');
 const list=JSON.parse(raw);
 if(!Array.isArray(list)||list.length>50)throw Error('Invalid saved plans');
 return list.filter(p=>p&&typeof p.id==='string'&&typeof p.name==='string'&&p.name.length<=80&&typeof p.date==='string'&&(!p.date||/^\d{4}-\d{2}-\d{2}$/.test(p.date))&&Array.isArray(p.points)&&p.points.length>=1&&p.points.length<=12&&p.points.every(validPoint));
}
function listPlans(){
 const select=el('savedPlans');select.replaceChildren(new Option('Choose a plan',''));
 try{for(const p of readPlans())select.add(new Option(p.name+(p.date?' · '+p.date:''),p.id));select.value=selectedPlan||'';}catch(e){notice('Saved plans unavailable.');}
}
el('savePlan').onclick=()=>{
 const name=el('planName').value.trim(),date=el('planDate').value;
 if(!name||!points.length){notice('Enter a trip name and add at least one waypoint. Imported GPX can be exported separately.');return;}
 try{const plans=readPlans(),id=selectedPlan||crypto.randomUUID();const entry={id,name,date,points:points.map(p=>({lat:p.lat,lon:p.lon}))};const next=plans.filter(p=>p.id!==id);if(next.length>=50)throw Error('Maximum 50 saved plans');next.push(entry);localStorage.setItem(planKey,JSON.stringify(next));selectedPlan=id;listPlans();notice('Trip plan saved locally. Route calculation is not saved.');}catch(e){notice('Unable to save: '+e.message);}
};
el('loadPlan').onclick=()=>{
 try{const p=readPlans().find(p=>p.id===el('savedPlans').value);if(!p){notice('Choose a saved plan.');return;}resetEndpoints();invalidate();destination=null;selectedPlan=p.id;points=p.points.map(x=>({lat:x.lat,lon:x.lon}));el('planName').value=p.name;el('planDate').value=p.date;refresh();if(ready){const bounds=new maplibregl.LngLatBounds();points.forEach(x=>bounds.extend([x.lon,x.lat]));map.fitBounds(bounds,{padding:70,maxZoom:15});}notice('Saved waypoints opened. Calculate route when routing is available.');}catch(e){notice('Unable to open saved plan.');}
};
el('newPlan').onclick=()=>{if(points.length&&!confirm('Start a new plan? Unsaved edits will be discarded.'))return;resetEndpoints();invalidate();destination=null;points=[];selectedPlan=null;el('planName').value='';el('planDate').value='';listPlans();refresh();notice('New trip plan.');};
el('deletePlan').onclick=()=>{const id=el('savedPlans').value;if(!id||!confirm('Delete this saved plan from this browser?'))return;try{localStorage.setItem(planKey,JSON.stringify(readPlans().filter(p=>p.id!==id)));if(selectedPlan===id)selectedPlan=null;listPlans();notice('Saved plan deleted.');}catch(e){notice('Unable to delete plan.');}};
listPlans();

function distance(a,b){
 const rad=Math.PI/180, dlat=(b[1]-a[1])*rad,dlon=(b[0]-a[0])*rad;
 const h=Math.sin(dlat/2)**2+Math.cos(a[1]*rad)*Math.cos(b[1]*rad)*Math.sin(dlon/2)**2;
 return 12742000*Math.asin(Math.sqrt(Math.max(0,Math.min(1,h))));
}
function parseTrack(xml){
 if(/<!DOCTYPE|<!ENTITY/i.test(xml))throw Error('XML declarations are not allowed');
 const doc=new DOMParser().parseFromString(xml,'application/xml');
 if(doc.querySelector('parsererror')||doc.documentElement.localName!=='gpx')throw Error('Invalid GPX');
 const lines=[],heights=[];let count=0,total=0,up=0,down=0,complete=true;
 const segments=[...doc.getElementsByTagNameNS('*','trkseg')];
 if(!segments.length)throw Error('GPX must contain track segments');
 for(const seg of segments){
 const line=[],ele=[];
 for(const node of seg.children){
 if(node.localName!=='trkpt')continue;
 if(++count>50000)throw Error('Limit: 50,000 track points');
 const lat=node.getAttribute('lat'),lon=node.getAttribute('lon');
 if(!lat?.trim()||!lon?.trim()||!Number.isFinite(+lat)||!Number.isFinite(+lon)||Math.abs(+lat)>90||Math.abs(+lon)>180)throw Error('Invalid coordinates');
 const p=[+lon,+lat],raw=[...node.children].find(n=>n.localName==='ele')?.textContent?.trim();
 const z=raw&&Number.isFinite(+raw)&&+raw>=-12000&&+raw<=10000?+raw:null;
 if(z===null)complete=false;
 if(line.length){total+=distance(line[line.length-1],p);const prev=ele[ele.length-1];if(z!==null&&prev!==null){up+=Math.max(0,z-prev);down+=Math.max(0,prev-z);}}
 line.push(p);ele.push(z);
 }
 if(line.length>=2){lines.push(line);heights.push(ele);}
 }
 if(!lines.length)throw Error('No usable track segments');
 return {geometry:{type:'MultiLineString',coordinates:lines},heights,distance_m:total,up,down,complete};
}
function profile(data){
 const panel=el('routeElevation');panel.replaceChildren();panel.hidden=false;
 const p=document.createElement('p');p.textContent=data.complete?'GPX elevation (raw, unsmoothed): ↑ '+Math.round(data.up)+' m · ↓ '+Math.round(data.down)+' m':'Elevation incomplete; ascent and descent unavailable.';panel.append(p);
 if(!data.complete||data.distance_m<=0)return;
 let low=Infinity,high=-Infinity;for(const line of data.heights)for(const z of line){low=Math.min(low,z);high=Math.max(high,z);}
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 300 100');svg.setAttribute('width','100%');svg.setAttribute('role','img');svg.setAttribute('aria-label','GPX elevation from '+Math.round(low)+' to '+Math.round(high)+' metres');
 let travelled=0;
 data.geometry.coordinates.forEach((line,i)=>{const coords=[];line.forEach((point,j)=>{if(j)travelled+=distance(line[j-1],point);const x=8+284*travelled/data.distance_m,y=92-84*(data.heights[i][j]-low)/Math.max(1,high-low);coords.push(x.toFixed(2)+','+y.toFixed(2));});const path=document.createElementNS(ns,'polyline');path.setAttribute('points',coords.join(' '));path.setAttribute('fill','none');path.setAttribute('stroke','#16865b');path.setAttribute('stroke-width','2');svg.append(path);});
 panel.append(svg);
 const caption=document.createElement('p');caption.textContent=Math.round(low)+'–'+Math.round(high)+' m · '+(data.distance_m/1000).toFixed(2)+' km';panel.append(caption);
}
// Explicit A-to-B draft; only the build action replaces the active plan.
const endpointDraft={From:null,To:null};
let endpointGeneration=0, endpointMode=false, autoTimer=null, searchTimers={}, cancelMapPick=null;
el('cancelPick').onclick=()=>{if(cancelMapPick)cancelMapPick();endpointMsg('Map selection cancelled.');};
function autoEndpoints(){clearTimeout(autoTimer);if(!endpointMode||!endpointDraft.From||!endpointDraft.To)return;autoTimer=setTimeout(()=>buildEndpoints(true),180);}
function startEndpointMode(){if(endpointMode)return true;if(points.length&&!confirm('Replace the current route? Saved plans are preserved.'))return false;endpointMode=true;return true;}
function resetEndpoints(){clearTimeout(autoTimer);for(const t of Object.values(searchTimers))clearTimeout(t);endpointGeneration++;endpointMode=false;endpointDraft.From=endpointDraft.To=null;for(const side of ['From','To']){el('route'+side).value='';el(side.toLowerCase()+'Results').replaceChildren();}}
function editEndpoint(side){if(!startEndpointMode())return false;clearTimeout(autoTimer);endpointDraft[side]=null;invalidate();points=[];msg('');refresh();return true;}
const endpointMsg=s=>el('endpointStatus').textContent=s;
function endpointSet(side,p,label){
 endpointGeneration++;
 clearTimeout(searchTimers[side]);
 if(!validPoint(p)||!startEndpointMode())return;
 endpointDraft[side]={lat:p.lat,lon:p.lon};
 el('route'+side).value=label||p.lat.toFixed(5)+', '+p.lon.toFixed(5);
 el(side.toLowerCase()+'Results').replaceChildren();
 endpointMsg(side+' selected. '+(endpointDraft.From&&endpointDraft.To?'Calculating route automatically…':'Select the other endpoint.'));autoEndpoints();
}
function coordinateInput(value){
 const match=value.trim().match(/^([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)$/);
 if(!match)return null;
 const p={lat:Number(match[1]),lon:Number(match[2])};
 return validPoint(p)?p:null;
}
function findEndpoint(side){
 const field=el('route'+side), out=el(side.toLowerCase()+'Results'), q=field.value.trim().normalize('NFC').toLocaleLowerCase();
 endpointGeneration++;if(!editEndpoint(side))return;out.replaceChildren();
 const p=coordinateInput(field.value);if(p){endpointSet(side,p);return;}
 if(q.length<2){endpointMsg('Enter at least two characters or valid latitude, longitude.');return;}
 const candidates=[...features,...(window.kurdwaySettlementSearch?.()||[])];
 if(ready&&map){try{candidates.push(...map.queryRenderedFeatures());}catch(e){/* map is changing */}}
 const seen=new Set();let count=0;
 for(const f of candidates){
  const c=f.geometry?.coordinates, props=f.properties||{};
  if(f.geometry?.type!=='Point'||!Array.isArray(c)||!validPoint({lon:c[0],lat:c[1]}))continue;
  const labels=Object.entries(props).filter(([k,v])=>(k==='name'||k.startsWith('name:')||k==='alt_name')&&typeof v==='string').map(x=>x[1]);
  if(!labels.some(v=>v.normalize('NFC').toLocaleLowerCase().includes(q)))continue;
  const title=labels[0],key=title+'|'+c.slice(0,2).map(v=>v.toFixed(4)).join(',');
  if(seen.has(key))continue;seen.add(key);
  const b=document.createElement('button');b.type='button';b.textContent=title+' · '+c[1].toFixed(4)+', '+c[0].toFixed(4);
  b.onclick=()=>endpointSet(side,{lon:c[0],lat:c[1]},title);out.append(b);if(++count>=12)break;
 }
 endpointMsg(count?'Select a matching place.':'No match in loaded map or catalogue. Move the map, enter coordinates or pick a point.');
}
for(const side of ['From','To']){
 el('route'+side).oninput=()=>{endpointGeneration++;clearTimeout(searchTimers[side]);if(!editEndpoint(side))return;el(side.toLowerCase()+'Results').replaceChildren();const p=coordinateInput(el('route'+side).value);if(p){endpointDraft[side]=p;autoEndpoints();}else if(el('route'+side).value.trim().length>=2){searchTimers[side]=setTimeout(()=>findEndpoint(side),250);}};
 el('route'+side).onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();clearTimeout(searchTimers[side]);findEndpoint(side);}};
 el('find'+side).onclick=()=>findEndpoint(side);
 el('map'+side).onclick=()=>{
  if(picking||!ready){endpointMsg('Map unavailable or another point selection is active.');return;}
  if(!startEndpointMode())return;endpointGeneration++;picking=true;openPanel(null);map.getCanvas().style.cursor='crosshair';
  const cancel=()=>{picking=false;cancelMapPick=null;el('cancelPick').hidden=true;map.getCanvas().style.cursor='';map.off('click',choose);document.removeEventListener('keydown',key);window.removeEventListener('pagehide',cancel);};
  cancelMapPick=cancel;el('cancelPick').hidden=false;endpointMsg('Tap '+(side==='From'?'your start':'your destination')+' on the map.');
  const key=e=>{if(e.key==='Escape'){cancel();openPanel('planPanel');}};
  const choose=e=>{cancel();endpointSet(side,{lat:e.lngLat.lat,lon:e.lngLat.wrap().lng});};
  map.on('click',choose);document.addEventListener('keydown',key);window.addEventListener('pagehide',cancel,{once:true});
 };
}
el('gpsFrom').onclick=()=>{
 if(!gpsAllowed()){endpointMsg('GPS unavailable. Choose start on map.');return;}
 if(picking || !editEndpoint('From'))return;
 el('routeFrom').value='';
 el('fromResults').replaceChildren();
 clearTimeout(searchTimers.From);
 const gen=++endpointGeneration;endpointMsg('Waiting for GPS…');
 navigator.geolocation.getCurrentPosition(pos=>{if(gen!==endpointGeneration)return;const point=window.KurdwayLiveNavigation.routeOrigin(pos);
 if(!point){endpointMsg('GPS accuracy insufficient or position expired. Pick a point on map.');return;}
 endpointSet('From',point,'My location');},()=>{if(gen===endpointGeneration)endpointMsg('GPS unavailable. Pick a point on map.');},{enableHighAccuracy:true,maximumAge:0,timeout:15000});
};
el('swapEndpoints').onclick=()=>{
 if(picking||!startEndpointMode())return;
 endpointGeneration++;
 kwAccessTarget=null;
 invalidate();
 points=[];
 refresh();
 for(const timer of Object.values(searchTimers))clearTimeout(timer);
 [endpointDraft.From,endpointDraft.To]=[endpointDraft.To,endpointDraft.From];const a=el('routeFrom'),b=el('routeTo');[a.value,b.value]=[b.value,a.value];el('fromResults').replaceChildren();el('toResults').replaceChildren();endpointMsg('Start and destination swapped.');autoEndpoints();};
function buildEndpoints(automatic=false){
 if(picking){endpointMsg('Finish selecting a point on the map first.');return;}
 const a=endpointDraft.From||coordinateInput(el('routeFrom').value),b=endpointDraft.To||coordinateInput(el('routeTo').value);
 if(!validPoint(a)||!validPoint(b)){endpointMsg('Select a result or valid coordinates for both endpoints.');return;}
 if(distance([a.lon,a.lat],[b.lon,b.lat])<1){endpointMsg('Choose different start and destination points.');return;}
 if(!startEndpointMode())return;
 endpointGeneration++;invalidate();destination=null;selectedPlan=null;el('planName').value='';el('planDate').value='';points=[a,b];refresh();endpointMsg('');el('calculateRoute').click();
}
el('buildEndpoints').onclick=()=>buildEndpoints();
el('quickAB').onclick=()=>{
 if(picking||!ready||!startEndpointMode())return;
 resetEndpoints();endpointMode=true;invalidate();points=[];selectedPlan=null;refresh();picking=true;openPanel(null);map.getCanvas().style.cursor='crosshair';el('quickAB').textContent='Tap start A';
 const cancel=()=>{picking=false;map.getCanvas().style.cursor='';map.off('click',choose);document.removeEventListener('keydown',key);window.removeEventListener('pagehide',cancel);el('quickAB').textContent='Pick on map';cancelMapPick=null;el('cancelPick').hidden=true;};
 cancelMapPick=cancel;el('cancelPick').hidden=false;endpointMsg('Tap start A, then destination B.');
 const key=e=>{if(e.key==='Escape'){cancel();resetEndpoints();openPanel('planPanel');}};
 const choose=e=>{const p={lat:e.lngLat.lat,lon:e.lngLat.wrap().lng};if(!validPoint(p))return;if(!endpointDraft.From){endpointSet('From',p);points=[p];refresh();el('quickAB').textContent='Tap destination B';endpointMsg('Now tap destination B.');return;}cancel();endpointSet('To',p);};
 map.on('click',choose);document.addEventListener('keydown',key);window.addEventListener('pagehide',cancel,{once:true});
};

// Local device speech only. These are route summaries and GPS proximity alerts, not turn instructions.
const speech=window.speechSynthesis;
const voiceText={
 en:{ready:'Voice guidance is ready.',start:(km,min)=>'Route is '+km+' kilometres. Estimated time '+min+' minutes.',off:'You may be off the route. Check the map.',end:'You are near the mapped end of the route. Check your destination.'},
 nb:{ready:'Stemmeveiledning er klar.',start:(km,min)=>'Ruten er '+km+' kilometer. Beregnet tid '+min+' minutter.',off:'Du kan ha gått utenfor ruten. Sjekk kartet.',end:'Du er nær rutens kartlagte sluttpunkt. Kontroller destinasjonen.'},
 sv:{ready:'Röstvägledning är klar.',start:(km,min)=>'Rutten är '+km+' kilometer. Beräknad tid '+min+' minuter.',off:'Du kan ha avvikit från rutten. Kontrollera kartan.',end:'Du är nära ruttens slutpunkt på kartan. Kontrollera destinationen.'},
 ckb:{ready:'ڕێنمایی دەنگی ئامادەیە.',start:(km,min)=>'درێژی ڕێگاکە '+km+' کیلۆمەترە. کاتی خەمڵێنراو '+min+' خولەکە.',off:'لەوانەیە لە ڕێگاکە دوور کەوتبیتەوە. نەخشەکە بپشکنە.',end:'لە نزیک کۆتایی ڕێگاکەیت. شوێنی مەبەستەکە بپشکنە.'},
 ku:{ready:'Rêberiya dengî amade ye.',start:(km,min)=>'Rê '+km+' kîlometre ye. Dema texmînî '+min+' deqe ye.',off:'Dibe ku tu ji rê derketibî. Nexşeyê kontrol bike.',end:'Tu nêzî dawiya rê yî. Cihê armancê kontrol bike.'},
 fa:{ready:'راهنمای صوتی آماده است.',start:(km,min)=>'مسیر '+km+' کیلومتر است. زمان تقریبی '+min+' دقیقه است.',off:'ممکن است از مسیر خارج شده باشید. نقشه را بررسی کنید.',end:'به انتهای مسیر روی نقشه نزدیک شده‌اید. مقصد را بررسی کنید.'},
 ar:{ready:'الإرشاد الصوتي جاهز.',start:(km,min)=>'طول المسار '+km+' كيلومتر. الوقت المقدر '+min+' دقيقة.',off:'قد تكون خارج المسار. تحقق من الخريطة.',end:'أنت قريب من نهاية المسار على الخريطة. تحقق من وجهتك.'},
 tr:{ready:'Sesli rehber hazır.',start:(km,min)=>'Rota '+km+' kilometre. Tahmini süre '+min+' dakika.',off:'Rotadan sapmış olabilirsiniz. Haritayı kontrol edin.',end:'Haritadaki rota bitişine yaklaştınız. Hedefinizi kontrol edin.'}
};
let voiceTrip=null;
function voiceLang(){const l=el('voiceLanguage').value;return l==='auto'?el('language').value:l;}
function localVoice(){const l=voiceLang();const aliases=l==='nb'?['nb','no']:l==='ku'?['ku','kmr']:[l];return speech?.getVoices().find(v=>v.localService&&aliases.includes(v.lang.toLowerCase().split(/[-_]/)[0]));}
function voiceState(){const v=localVoice();el('voiceStatus').textContent=!el('voiceEnabled').checked?'Voice off':v?'Local voice: '+v.name+' · route summaries and proximity alerts only.':'No matching local voice installed for this language. Text guidance remains available.';return v;}
function sayVoice(key,...args){if(!el('voiceEnabled').checked||!speech)return;const v=voiceState(),t=voiceText[voiceLang()];if(!v||!t)return;const value=typeof t[key]==='function'?t[key](...args):t[key];if(!value)return;const u=new SpeechSynthesisUtterance(value);u.voice=v;u.lang=v.lang;u.onerror=()=>{el('voiceStatus').textContent='Speech unavailable. Check device voice settings.';};speech.cancel();speech.speak(u);}
function stopVoiceTrip(){voiceTrip=null;if(speech)speech.cancel();}
function startVoiceTrip(){if(!route||!Number.isFinite(route.duration_s)||!el('voiceEnabled').checked)return;voiceTrip={route,offCount:0,announcedOff:false,arrived:false,last:0};sayVoice('start',(route.distance_m/1000).toFixed(1),Math.round(route.duration_s/60));}
function segmentGap(p,a,b){const k=Math.PI/180*6371000,c=Math.cos(p[1]*Math.PI/180);const xy=q=>[(((q[0]-p[0]+540)%360)-180)*k*c,(q[1]-p[1])*k];const x=xy(a),y=xy(b),dx=y[0]-x[0],dy=y[1]-x[1],t=Math.max(0,Math.min(1,-(x[0]*dx+x[1]*dy)/(dx*dx+dy*dy||1)));return Math.hypot(x[0]+t*dx,x[1]+t*dy);}
window.addEventListener('kurdway:gps-fix',e=>{const v=voiceTrip,p=e.detail;if(!v||!el('voiceEnabled').checked||gpsWatch===null||p.accuracy>30||Date.now()-p.time>15000||Date.now()-v.last<3000)return;v.last=Date.now();const pt=[p.longitude,p.latitude],lines=v.route.geometry.coordinates;let gap=Infinity;for(const line of lines)for(let i=1;i<line.length;i++)gap=Math.min(gap,segmentGap(pt,line[i-1],line[i]));const last=lines[lines.length-1],end=last[last.length-1];if(!v.arrived&&distance(pt,end)<=25&&gap<=30){v.arrived=true;sayVoice('end');return;}if(v.arrived)return;if(gap>Math.max(60,p.accuracy*2)){v.offCount++;if(v.offCount>=3&&!v.announcedOff){v.announcedOff=true;sayVoice('off');}}else if(gap<35){v.offCount=0;v.announcedOff=false;}});
el('voiceEnabled').onchange=()=>{if(!el('voiceEnabled').checked)stopVoiceTrip();voiceState();if(el('voiceEnabled').checked)sayVoice('ready');};
el('voiceLanguage').onchange=()=>{if(speech)speech.cancel();try{localStorage.setItem('kurdway-voice-language',el('voiceLanguage').value);}catch(e){}voiceState();};
el('language').addEventListener('change',()=>{if(speech)speech.cancel();voiceState();});
el('voiceTest').onclick=()=>{el('voiceEnabled').checked=true;voiceState();sayVoice('ready');};
try{const l=localStorage.getItem('kurdway-voice-language');if([...el('voiceLanguage').options].some(o=>o.value===l))el('voiceLanguage').value=l;}catch(e){}
if(speech?.addEventListener)speech.addEventListener('voiceschanged',voiceState);
window.addEventListener('pagehide',stopVoiceTrip);window.addEventListener('kurdway:gps-stop',stopVoiceTrip);voiceState();

el('importGPX').onchange=async()=>{
 const file=el('importGPX').files[0];el('importGPX').value='';if(!file)return;
 if(!ready){msg('Wait until the map is ready before importing.');return;}
 if(file.size>5*1024*1024){msg('GPX limit: 5 MB');return;}
 resetEndpoints();invalidate();const gen=revision;points=[];refresh();
 try{const data=parseTrack(await file.text());if(gen!==revision)return;route=data;refresh();profile(data);msg((data.distance_m/1000).toFixed(2)+' km · Imported GPX, unverified. No turn-by-turn directions.');
 if(ready){const bounds=new maplibregl.LngLatBounds();for(const line of data.geometry.coordinates)for(const p of line)bounds.extend(p);map.fitBounds(bounds,{padding:70,maxZoom:16});}
 }catch(e){if(gen===revision)msg(e.message);}
};
refresh();
})();
