'use strict';
(()=>{
const el=id=>document.getElementById(id);
let points=[],route=null,markers=[],picking=false,request=null,revision=0;
const msg=s=>el('routeStatus').textContent=s;
const empty=()=>({type:'FeatureCollection',features:[]});
function draw(){
 if(!ready||!map)return;
 if(!map.getSource('kw-planned-route')){
  map.addSource('kw-planned-route',{type:'geojson',data:empty()});
  map.addLayer({id:'kw-planned-route-line',type:'line',source:'kw-planned-route',paint:{'line-color':'#8627c9','line-width':5,'line-opacity':0.9}});
 }
 map.getSource('kw-planned-route').setData(route?{type:'Feature',properties:{},geometry:route.geometry}:empty());
 for(const marker of markers)marker.remove();markers=[];
 points.forEach((p,i)=>{
 const b=document.createElement('span');b.textContent=String(i+1);b.style.cssText='background:#fff;color:#183d2d;border:2px solid #183d2d;border-radius:50%;padding:5px;font-weight:bold';
 markers.push(new maplibregl.Marker({element:b}).setLngLat([p.lon,p.lat]).addTo(map));
 });
}
function refresh(){
 el('waypoints').replaceChildren();
 points.forEach((p,i)=>{const li=document.createElement('li');li.textContent=(i===0?'Start':i===points.length-1?'Destination':'Via')+' · '+p.lat.toFixed(5)+', '+p.lon.toFixed(5);el('waypoints').append(li);});
 el('calculateRoute').disabled=points.length<2||!!request;
 el('undoWaypoint').disabled=!points.length;
 el('exportRoute').disabled=!route;
 draw();
}
function invalidate(){
 revision++;if(request)request.abort();request=null;route=null;el('routeInstructions').replaceChildren();el('routeElevation').replaceChildren();el('routeElevation').hidden=true;
}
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
el('undoWaypoint').onclick=()=>{invalidate();points.pop();refresh();msg('Waypoint removed.');};
el('clearRoute').onclick=()=>{invalidate();points=[];refresh();msg('Route cleared.');};
el('calculateRoute').onclick=async()=>{
 if(points.length<2||request)return;
 invalidate();const gen=revision;const ctrl=new AbortController();request=ctrl;refresh();msg('Calculating on local routing engine…');
 const timer=setTimeout(()=>ctrl.abort(),30000);
 try{
 const res=await fetch('/api/routes/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({points}),signal:ctrl.signal,credentials:'omit',cache:'no-store'});
 const data=await res.json();
 if(gen!==revision)return;
 if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'Route request failed');
 if(data.geometry?.type!=='MultiLineString'||!Array.isArray(data.geometry.coordinates)||!Number.isFinite(data.distance_m)||!Number.isFinite(data.duration_s))throw Error('Invalid route response');
 route=data;refresh();
 msg((data.distance_m/1000).toFixed(2)+' km · '+Math.round(data.duration_s/60)+' min estimated · Unverified OSM route. Check access and hazards. Elevation profile unavailable.');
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
