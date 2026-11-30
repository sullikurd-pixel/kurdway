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
 const marker=new maplibregl.Marker({element:b,draggable:true}).setLngLat([p.lon,p.lat]).addTo(map);marker.on('dragend',()=>{const q=marker.getLngLat().wrap();invalidate();points[i]={lat:q.lat,lon:q.lng};refresh();msg('Waypoint moved. Save changes or recalculate.');});markers.push(marker);
 });
}
window.addEventListener('kurdway:plan-place',e=>{
 const c=e.detail;
 if(!Array.isArray(c)||c.length!==2||!c.every(Number.isFinite)||Math.abs(c[0])>180||Math.abs(c[1])>90)return;
 openPanel('planPanel');
 if(points.length>=12){msg('Maximum 12 waypoints');return;}
 invalidate();destination=null;points.push({lon:c[0],lat:c[1]});refresh();msg(points.length===1?'Start added. Select your next waypoint.':'Waypoint added. Save or calculate the route.');
});
function refresh(){
 el('followRoute').disabled=!route;
 el('routeOriginGPS').hidden=el('routeOriginMap').hidden=!destination;
 el('waypoints').replaceChildren();
 points.forEach((p,i)=>{const li=document.createElement('li');li.textContent=(i===0?'Start':i===points.length-1?'Destination':'Via')+' · '+p.lat.toFixed(5)+', '+p.lon.toFixed(5);for(const [label,action,disabled] of [['↑',()=>{[points[i-1],points[i]]=[points[i],points[i-1]];},i===0],['↓',()=>{[points[i+1],points[i]]=[points[i],points[i+1]];},i===points.length-1],['Remove',()=>points.splice(i,1),false]]){const b=document.createElement('button');b.type='button';b.textContent=label;b.disabled=disabled;b.setAttribute('aria-label',label+' waypoint '+(i+1));b.onclick=()=>{invalidate();action();refresh();msg('Plan edited. Save changes or recalculate.');};li.append(b);}el('waypoints').append(li);});
 el('calculateRoute').disabled=points.length<2||!!request;
 el('undoWaypoint').disabled=!points.length;
 el('exportRoute').disabled=!route;
 draw();
}
function invalidate(){
 originGeneration++;
 revision++;if(request)request.abort();request=null;route=null;el('routeInstructions').replaceChildren();el('routeElevation').replaceChildren();el('routeElevation').hidden=true;
}
window.addEventListener('kurdway:navigate-place',e=>{
 const c=e.detail;
 if(!Array.isArray(c)||c.length!==2||!c.every(Number.isFinite)||Math.abs(c[0])>180||Math.abs(c[1])>90||picking)return;
 if(points.length&&!confirm('Replace the current unsaved route? Saved plans are preserved.'))return;
 invalidate();destination={lon:c[0],lat:c[1]};points=[destination];selectedPlan=null;el('planName').value='';el('planDate').value='';openPanel('planPanel');refresh();msg('Destination selected. Choose your GPS or a start point on the map.');
});
function setOrigin(p){const target=destination;if(!target)return;invalidate();points=[p,target];destination=null;refresh();openPanel('planPanel');el('calculateRoute').click();}
el('routeOriginGPS').onclick=()=>{
 if(!destination||!gpsAllowed()){msg('GPS unavailable. Choose a start point on the map.');return;}
 const gen=++originGeneration;msg('Waiting for current GPS position…');
 navigator.geolocation.getCurrentPosition(pos=>{if(gen!==originGeneration)return;const p={lon:pos.coords.longitude,lat:pos.coords.latitude};if(!validPoint(p)||pos.coords.accuracy>100){msg('GPS accuracy insufficient. Choose start on map.');return;}setOrigin(p);},()=>{if(gen===originGeneration)msg('GPS unavailable. Choose start on map.');},{enableHighAccuracy:true,maximumAge:0,timeout:15000});
};
el('routeOriginMap').onclick=()=>{if(!destination||picking||!ready)return;originGeneration++;picking=true;openPanel(null);map.getCanvas().style.cursor='crosshair';const cancel=()=>{picking=false;map.getCanvas().style.cursor='';map.off('click',choose);document.removeEventListener('keydown',key);};const key=e=>{if(e.key==='Escape'){cancel();openPanel('planPanel');}};const choose=e=>{cancel();setOrigin({lat:e.lngLat.lat,lon:e.lngLat.wrap().lng});};map.on('click',choose);document.addEventListener('keydown',key);};
el('followRoute').onclick=()=>{if(!route)return;openPanel('gpsPanel');if(tripStart===null)startGPS();else if(tripEnd===null&&gpsWatch===null)resumeGPS();else if(tripEnd!==null)gpsStatus('Export and clear the finished recording before starting another.');};
el('pickWaypoint').onclick=()=>{
 if(picking)return;
 if(!ready){msg('Map is not ready');return;}
 if(points.length>=12){msg('Maximum 12 waypoints');return;}
 picking=true;openPanel(null);map.getCanvas().style.cursor='crosshair';
 const cancel=()=>{picking=false;window.removeEventListener('pagehide',cancel);map.getCanvas().style.cursor='';map.off('click',choose);document.removeEventListener('keydown',key);};
 const key=e=>{if(e.key==='Escape'){cancel();openPanel('planPanel');}};
 const choose=e=>{if(!picking)return;cancel();invalidate();points.push({lat:e.lngLat.lat,lon:e.lngLat.wrap().lng});refresh();openPanel('planPanel');msg('Point added. Calculate or add another point.');};
 document.addEventListener('keydown',key);window.addEventListener('pagehide',cancel,{once:true});map.on('click',choose);
};
el('undoWaypoint').onclick=()=>{invalidate();destination=null;points.pop();refresh();msg('Waypoint removed.');};
el('clearRoute').onclick=()=>{invalidate();destination=null;points=[];refresh();msg('Route cleared.');};
el('routeActivity').onchange=()=>{invalidate();refresh();msg('Activity changed. Calculate the route again.');};
el('calculateRoute').onclick=async()=>{
 if(points.length<2||request)return;
 destination=null;
 invalidate();const gen=revision;const ctrl=new AbortController();request=ctrl;refresh();msg('Calculating on local routing engine…');
 const timer=setTimeout(()=>ctrl.abort(),30000);
 try{
 const res=await fetch('/api/routes/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({points,activity:el('routeActivity').value}),signal:ctrl.signal,credentials:'omit',cache:'no-store'});
 const data=await res.json();
 if(gen!==revision)return;
 if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'Route request failed');
 if(data.geometry?.type!=='MultiLineString'||!Array.isArray(data.geometry.coordinates)||!Number.isFinite(data.distance_m)||!Number.isFinite(data.duration_s))throw Error('Invalid route response');
 route=data;refresh();
 msg((data.distance_m/1000).toFixed(2)+' km · '+Math.round(data.duration_s/60)+' min estimated'+(el('routeActivity').value==='running'?' (walking pace)':'')+(Number.isFinite(data.ascent_m)?' · ↑ '+data.ascent_m+' m':'')+' · '+data.source+' · Unverified route. Check access and hazards. Follow map only; no turn-by-turn guidance.');
 for(const step of data.instructions||[]){const li=document.createElement('li');li.textContent=step.instruction+' · '+step.distance_m+' m';el('routeInstructions').append(li);}
 const bounds=new maplibregl.LngLatBounds();for(const line of route.geometry.coordinates)for(const p of line)bounds.extend(p);if(!bounds.isEmpty())map.fitBounds(bounds,{padding:70,maxZoom:16});
 }catch(e){if(gen===revision)msg(e.name==='AbortError'?'Route calculation timed out.':e.message);}
 finally{clearTimeout(timer);if(gen===revision){request=null;refresh();}}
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
 try{const p=readPlans().find(p=>p.id===el('savedPlans').value);if(!p){notice('Choose a saved plan.');return;}invalidate();destination=null;selectedPlan=p.id;points=p.points.map(x=>({lat:x.lat,lon:x.lon}));el('planName').value=p.name;el('planDate').value=p.date;refresh();if(ready){const bounds=new maplibregl.LngLatBounds();points.forEach(x=>bounds.extend([x.lon,x.lat]));map.fitBounds(bounds,{padding:70,maxZoom:15});}notice('Saved waypoints opened. Calculate route when routing is available.');}catch(e){notice('Unable to open saved plan.');}
};
el('newPlan').onclick=()=>{if(points.length&&!confirm('Start a new plan? Unsaved edits will be discarded.'))return;invalidate();destination=null;points=[];selectedPlan=null;el('planName').value='';el('planDate').value='';listPlans();refresh();notice('New trip plan.');};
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
el('importGPX').onchange=async()=>{
 const file=el('importGPX').files[0];el('importGPX').value='';if(!file)return;
 if(!ready){msg('Wait until the map is ready before importing.');return;}
 if(file.size>5*1024*1024){msg('GPX limit: 5 MB');return;}
 invalidate();const gen=revision;points=[];refresh();
 try{const data=parseTrack(await file.text());if(gen!==revision)return;route=data;refresh();profile(data);msg((data.distance_m/1000).toFixed(2)+' km · Imported GPX, unverified. No turn-by-turn directions.');
 if(ready){const bounds=new maplibregl.LngLatBounds();for(const line of data.geometry.coordinates)for(const p of line)bounds.extend(p);map.fitBounds(bounds,{padding:70,maxZoom:16});}
 }catch(e){if(gen===revision)msg(e.message);}
};
refresh();
})();
