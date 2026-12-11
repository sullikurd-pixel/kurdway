
'use strict';
(()=>{
const el=id=>document.getElementById(id),empty=()=>({type:'FeatureCollection',features:[]});
const select=el('kwExtraCategory'),toggle=el('kwExtraEnabled'),group=el('kwExtraGroup'),info=el('kwExtraStatus'),results=el('kwExtraResults'),query=el('kwExtraQuery');
if(!select||!toggle)return;
let timer,controller,searchController,marker,selected=null;
function status(s){info.textContent=s}
function clear(){if(map?.getSource('kw-extra'))map.getSource('kw-extra').setData(empty())}
function choose(f){
 const p=f.properties||{},c=f.geometry?.coordinates;
 if(f.geometry?.type!=='Point'||!Array.isArray(c)||c.length<2||!c.slice(0,2).every(Number.isFinite))return;
 selected=f;const target=el('kwExtraSelected');target.replaceChildren();
 const title=document.createElement('strong');title.textContent=p.name||p.category||'Mapped feature';target.append(title);
 const note=document.createElement('p');note.textContent=(p.category||'')+' · '+(p.position_type==='geometry_reference'?'Geometry reference only; not a trailhead or entrance.':'Mapped point; access and safety not verified.');target.append(note);
 if(ready){if(marker)marker.remove();marker=new maplibregl.Marker({color:'#202e5c'}).setLngLat(c.slice(0,2)).addTo(map);map.flyTo({center:c.slice(0,2),zoom:Math.max(12,map.getZoom())})}
 if(p.position_type!=='geometry_reference'){
 const b=document.createElement('button');b.textContent='Plan route to mapped point';b.onclick=()=>window.dispatchEvent(new CustomEvent('kurdway:destination-from-explore',{detail:{lat:c[1],lon:c[0],title:p.name||p.category}}));target.append(b);
 }
}
function init(){
 if(map.getSource('kw-extra'))return;
 map.addSource('kw-extra',{type:'geojson',data:empty(),attribution:'© OpenStreetMap contributors (ODbL)'});
 map.addLayer({id:'kw-extra-fill',type:'fill',source:'kw-extra',filter:['==',['geometry-type'],'Polygon'],paint:{'fill-color':'#3585a3','fill-opacity':.20}});
 map.addLayer({id:'kw-extra-line',type:'line',source:'kw-extra',filter:['in',['geometry-type'],['literal',['LineString','Polygon']]],paint:{'line-color':'#287d9b','line-width':2}});
 map.addLayer({id:'kw-extra-point',type:'circle',source:'kw-extra',filter:['==',['geometry-type'],'Point'],paint:{'circle-radius':6,'circle-stroke-width':2,'circle-stroke-color':'#fff','circle-color':['match',['get','category'],'hospital','#b83245','police','#235bc2','spring','#167fa3','drinking_water','#167fa3','camp_site','#27864c','parking','#58657d','toilets','#58657d','#b47824']}});
 map.on('click','kw-extra-point',e=>{if(e.features?.length){openPanel('explorePanel');choose(e.features[0])}});
 map.on('moveend',schedule);
}
function schedule(){clearTimeout(timer);controller?.abort();timer=setTimeout(load,350)}
async function load(){
 if(!ready)return;
 try{init();if(!toggle.checked){clear();status('Extra layers off');return}
 const b=map.getBounds(),w=b.getWest(),s=b.getSouth(),e=b.getEast(),n=b.getNorth();
 if(e-w>2||n-s>2||w<-180||e>180||s<-90||n>90){clear();status('Zoom in to load local features.');return}
 const c=new AbortController();controller=c;
 const params=new URLSearchParams({west:w,south:s,east:e,north:n,region:el('region').value,category:select.value,group:group.value,limit:200});
 const res=await fetch('/api/geography/expansion?'+params,{signal:c.signal,credentials:'omit',cache:'no-store'});
 if(!res.ok)throw Error('Feature service '+res.status);
 const data=await res.json();if(c.signal.aborted)return;
 map.getSource('kw-extra').setData(data);
 status(data.features.length+' mapped features'+(data.truncated?' · zoom closer for more':'')+' · unverified');
 }catch(e){if(e.name!=='AbortError'){clear();status('Extra map data unavailable: '+e.message)}}
}
toggle.onchange=schedule;select.onchange=schedule;group.onchange=schedule;el('region').addEventListener('change',schedule);
el('kwExtraFind').onclick=async()=>{
 searchController?.abort();results.replaceChildren();const q=query.value.trim();if(q.length<2){status('Enter at least two characters');return}
 const c=new AbortController();searchController=c;
 try{const p=new URLSearchParams({q,region:el('region').value,category:select.value,language:el('language').value==='ku'?'kmr':el('language').value,limit:40});
 const res=await fetch('/api/geography/search?'+p,{signal:c.signal,credentials:'omit',cache:'no-store'});if(!res.ok)throw Error('Search '+res.status);
 const d=await res.json();if(c.signal.aborted)return;
 for(const f of d.features){const b=document.createElement('button');b.textContent=(f.properties.name||'Mapped place')+' · '+f.properties.category;b.onclick=()=>choose(f);results.append(b)}
 status(d.features.length+' matches · unverified');
 }catch(e){if(e.name!=='AbortError')status(e.message)}
};
query.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();el('kwExtraFind').click()}});
let attempts=0;const wait=setInterval(()=>{if(++attempts>120){clearInterval(wait);return}if(ready){clearInterval(wait);try{init()}catch(e){status(e.message)}}},250);
})();
