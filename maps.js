'use strict';
const by=id=>document.getElementById(id);
const words={en:['Explore mountains','Search peaks','Region','Refresh saved peaks'],ckb:['چیاکان بدۆزەرەوە','گەڕان بۆ لووتکە','ناوچە','لووتکە پاشەکەوتکراوەکان نوێ بکەوە'],ku:['Çiyayan keşif bike','Li lûtkeyan bigere','Herêm','Lûtkeyên tomarkirî nû bike']};
let map,features=[],busy=false,ready=false;
const status=t=>by('status').textContent=t;
function name(f){const p=f.properties,l=by('language').value;return p['name:'+l]||p.name||p['name:en']||p['name:ckb']||p['name:ku']||'Unnamed peak';}
function showProfile(f){
 const p=f.properties, panel=by('profile');
 panel.replaceChildren();
 const h=document.createElement('h2');h.textContent=name(f);panel.append(h);
 for(const [label,value] of [['Elevation (OSM)',p.ele||'Unknown'],['Sorani',p['name:ckb']||'Not recorded'],['Kurmanji',p['name:ku']||'Not recorded'],['Coordinates',f.geometry.coordinates.slice().reverse().map(n=>Number(n).toFixed(5)).join(', ')],['Verification','Not field verified']]){
 const line=document.createElement('p');line.textContent=label+': '+value;panel.append(line);
 }
 if(/^\d+$/.test(p.osm_id||'')){const a=document.createElement('a');a.href='https://www.openstreetmap.org/node/'+p.osm_id;a.textContent='OpenStreetMap source';a.target='_blank';a.rel='noopener noreferrer';panel.append(a);}
 panel.hidden=false;
}
function render(){const q=by('search').value.trim().toLocaleLowerCase(),region=by('region').value;const list=features.filter(f=>(region==='all'||f.properties.region===region)&&Object.values(f.properties).some(v=>String(v).toLocaleLowerCase().includes(q)));by('count').textContent=list.length+' regional records · not field verified';by('peaks').replaceChildren();for(const f of list.slice(0,300)){const b=document.createElement('button');b.textContent=name(f);const s=document.createElement('small');s.textContent=(f.properties.ele?f.properties.ele+' · ':'')+'OSM · '+f.properties.region;b.append(s);b.onclick=()=>{showProfile(f);if(!ready)return;map.flyTo({center:f.geometry.coordinates,zoom:12,pitch:map.getTerrain()?55:0});};by('peaks').append(b);}if(ready){map.getSource('peaks').setData({type:'FeatureCollection',features:[...new Map(list.map(f=>[f.properties.osm_id||f.id,f])).values()]});map.setLayoutProperty('peak-labels','text-field',['coalesce',['get','name:'+by('language').value],['get','name'],['get','name:en'],['get','name:ckb'],['get','name:ku'],'']);}}
function language(){const l=by('language').value;document.documentElement.lang=l;document.documentElement.dir=l==='ckb'?'rtl':'ltr';['heading','searchLabel','regionLabel','import'].forEach((id,i)=>by(id).textContent=words[l][i]);try{localStorage.setItem('kurdway-language',l);}catch(e){}render();}
try{const l=localStorage.getItem('kurdway-language');if(words[l])by('language').value=l;}catch(e){}
by('language').onchange=language;by('search').oninput=render;by('region').onchange=render;
for(const id of ['flat','terrain','reset','relief'])by(id).disabled=true;
try{if(window.maplibregl){try{maplibregl.setRTLTextPlugin('https://unpkg.com/@mapbox/mapbox-gl-rtl-text@0.3.0/dist/mapbox-gl-rtl-text.js',false).catch(e=>status('RTL text plugin failed: '+e.message));}catch(e){status('RTL text plugin unavailable: '+e.message);}map=new maplibregl.Map({container:'mountainmap',style:'https://tiles.openfreemap.org/styles/liberty',center:[43.5,36.4],zoom:6,maxPitch:70});map.addControl(new maplibregl.NavigationControl());map.addControl(new maplibregl.ScaleControl());map.on('error',()=>status('Some map resources failed to load. Check network or WebGL.'));map.on('load',()=>{map.addSource('elevation',{type:'raster-dem',tiles:['https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:15,attribution:'Elevation: AWS Terrain Tiles / Mapzen'});map.addLayer({id:'kw-hillshade',type:'hillshade',source:'elevation',layout:{visibility:'none'},paint:{'hillshade-exaggeration':0.45}} ,map.getStyle().layers.find(l=>l.type==='symbol')?.id);map.addSource('peaks',{type:'geojson',data:{type:'FeatureCollection',features:[]},cluster:true,clusterMaxZoom:10,clusterRadius:45});
 const canvas=document.createElement('canvas');canvas.width=32;canvas.height=32;const ctx=canvas.getContext('2d');ctx.beginPath();ctx.moveTo(16,3);ctx.lineTo(30,28);ctx.lineTo(2,28);ctx.closePath();ctx.fillStyle='#22533e';ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.stroke();ctx.beginPath();ctx.moveTo(16,8);ctx.lineTo(21,17);ctx.lineTo(16,14);ctx.lineTo(11,17);ctx.closePath();ctx.fillStyle='#fff';ctx.fill();map.addImage('kw-mountain',ctx.getImageData(0,0,32,32),{pixelRatio:2});
 map.addLayer({id:'peak-clusters',type:'circle',source:'peaks',filter:['has','point_count'],paint:{'circle-color':'#22533e','circle-radius':['step',['get','point_count'],17,50,23,200,29],'circle-stroke-color':'#fff','circle-stroke-width':2}});
 map.addLayer({id:'cluster-count',type:'symbol',source:'peaks',filter:['has','point_count'],layout:{'text-field':['get','point_count_abbreviated'],'text-size':12},paint:{'text-color':'#fff'}});
 map.on('click','peak-clusters',async e=>{const f=e.features[0];try{const zoom=await map.getSource('peaks').getClusterExpansionZoom(f.properties.cluster_id);map.easeTo({center:f.geometry.coordinates,zoom});}catch(err){status('Cluster zoom unavailable: '+err.message);}});
 map.addLayer({id:'peak-dots',type:'symbol',source:'peaks',filter:['!', ['has','point_count']],layout:{'icon-image':'kw-mountain','icon-size':1,'icon-allow-overlap':true}});map.on('click','peak-dots',e=>{const f=e.features[0];showProfile(f);const div=document.createElement('div');div.textContent=name(f)+' — '+(f.properties.ele||'Elevation unknown')+' · OSM, unverified';new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(div).addTo(map);});map.addLayer({id:'peak-labels',type:'symbol',source:'peaks',filter:['!', ['has','point_count']],minzoom:9,layout:{'text-field':['get','name'],'text-size':13,'text-offset':[0,1.2],'text-anchor':'top'},paint:{'text-color':'#233d32','text-halo-color':'#fff','text-halo-width':1.5}});ready=true;for(const id of ['flat','terrain','reset','relief'])by(id).disabled=false;render();status('Online vector map ready. Select 3D to enable elevation terrain.');});}else status('MapLibre library did not load. Use the original map.');}catch(e){status('Map initialization failed: '+e.message);}
setTimeout(()=>{if(!ready)status('3D map did not become ready. Check WebGL and network, or open the original map.');},20000);
by('flat').onclick=()=>{map.setTerrain(null);map.setLayoutProperty('kw-hillshade','visibility','none');map.easeTo({pitch:0,bearing:0});};
by('terrain').onclick=()=>{try{map.setTerrain({source:'elevation',exaggeration:1});map.setLayoutProperty('kw-hillshade','visibility','visible');const c=map.getCenter();map.flyTo({center:map.getZoom()<10?[44.86,36.73]:[c.lng,c.lat],pitch:65,bearing:25,zoom:Math.max(map.getZoom(),11)});status('3D terrain requested; checking elevation data…');map.once('idle',()=>{if(!map.getTerrain())return;const h=map.queryTerrainElevation(map.getCenter());status(Number.isFinite(h)?'3D elevation available at map center: '+Math.round(h)+' m (DEM estimate).':'Elevation unavailable at map center.');});}catch(e){status('3D error: '+e.message);}};
by('relief').onclick=()=>{map.setTerrain(null);map.setLayoutProperty('kw-hillshade','visibility','visible');map.easeTo({pitch:0,bearing:0});status('Terrain relief enabled; contour lines are not included.');};
by('fullscreen').onclick=()=>{const panel=by('mountainmap');if(document.fullscreenElement){document.exitFullscreen();}else if(panel.requestFullscreen){panel.requestFullscreen().catch(()=>status('Fullscreen unavailable.'));}else if(panel.webkitRequestFullscreen){panel.webkitRequestFullscreen();}else{status('Fullscreen unavailable in this browser.');}};
by('reset').onclick=()=>map.flyTo({center:[43.5,36.4],zoom:6,pitch:0,bearing:0});
async function loadCatalogue(){
 if(busy)return;
 busy=true;by('import').disabled=true;
 try{
 const res=await fetch('/api/geography/peaks',{cache:'no-store'});
 if(!res.ok)throw Error('HTTP '+res.status);
 const data=await res.json();
 if(data.type!=='FeatureCollection'||!Array.isArray(data.features))throw Error('Invalid catalogue');
 features=data.features;
 render();
 by('catalogueStatus').textContent=features.length?features.length+' stored OSM records · approximate search regions · unverified':'Catalogue empty. Run the local geography importer first.';
 }catch(e){by('catalogueStatus').textContent='Catalogue unavailable: '+e.message;}
 finally{busy=false;by('import').disabled=false;}
}
by('import').onclick=loadCatalogue;
language();
loadCatalogue();