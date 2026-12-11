(()=>{"use strict";
const el=id=>document.getElementById(id);
const labels={en:["Cities and villages","Load settlements","Loading…","No matching imported places","Showing up to 100 matches; catalogue may be incomplete","Unable to load settlements"],ckb:["شار و گوندەکان","بارکردنی شوێنەکان","بار دەکرێت…","هیچ شوێنێک نەدۆزرایەوە","تا ١٠٠ ئەنجام؛ داتاکان لەوانەیە تەواو نەبن","بارکردن سەرکەوتوو نەبوو"],ku:["Bajar û gund","Cihan bar bike","Tê barkirin…","Cih nehat dîtin","Herî zêde 100 encam; katalog dibe ku ne temam be","Barkirin bi ser neket"]};

function atlasPlaceName(p,lang){
 const valid=v=>typeof v==="string"&&v.trim();
 const keys=lang==="ku"||lang==="kmr"
   ? ["name:kmr","name:ku"]
   : ["name:"+lang];

 for(const k of keys){
   const v=p[k];
   if(valid(v)){
     if(k==="name:ku"&&(lang==="ku"||lang==="kmr")
        &&!/\p{Script=Latin}/u.test(v))continue;
     return v;
   }
 }

 for(const k of ["name","name:en","name:ckb",
   "name:ku","name:kmr","alt_name"]){
   if(valid(p[k]))return p[k];
 }

 return "OSM";
}

let records=[],loaded=false,generation=0;

let viewportRecords=[];
let viewportController=null;
let viewportTimer=null;
let viewportGeneration=0;

const viewportMessages={
 en:["Zoom in to see local settlements",
     "Local mapped settlements",
     "Zoom closer for more",
     "Local map data unavailable"],
 ckb:["نەخشەکە نزیک بکەرەوە",
      "شار و گوندەکانی ناوچەکە",
      "بۆ زیاتر نزیک بکەرەوە",
      "داتای نەخشە بەردەست نییە"],
 ku:["Nexşeyê nêzîk bike",
     "Bajar û gundên herêmê",
     "Ji bo zêdetir nêzîk bike",
     "Daneyên nexşeyê ne berdest in"]
};

function viewportStatus(text){
 let node=el("atlasViewportStatus");
 if(!node){
   node=document.createElement("p");
   node.id="atlasViewportStatus";
   node.setAttribute("role","status");
   el("placesStatus").after(node);
 }
 node.textContent=text;
}

function viewportText(i){
 return (
   viewportMessages[el("language").value]
   ||viewportMessages.en
 )[i];
}

function scheduleViewport(){
 clearTimeout(viewportTimer);
 viewportController?.abort();
 viewportGeneration++;
 viewportRecords=[];
 drawPlaces();
 viewportTimer=setTimeout(loadViewport,350);
}

async function loadViewport(){
 if(!ready||!map)return;

 const generation=++viewportGeneration;

 viewportController?.abort();

 const controller=new AbortController();
 viewportController=controller;

 try{
   const b=map.getBounds();
   const w=b.getWest(),s=b.getSouth();
   const e=b.getEast(),n=b.getNorth();

   if(
      ![w,s,e,n].every(Number.isFinite)
      ||w>=e||s>=n
      ||e-w>2||n-s>2
      ||w< -180||e>180
      ||s< -90||n>90
      ||map.getZoom()<8
   ){
     viewportRecords=[];
     drawPlaces();
     viewportStatus(viewportText(0));
     return;
   }

   const params=new URLSearchParams({
     west:String(w),
     south:String(s),
     east:String(e),
     north:String(n),
     region:el("region").value,
     limit:"500"
   });

   const res=await fetch(
     "/api/geography/places/viewport?"+params,
     {
       signal:controller.signal,
       credentials:"omit",
       cache:"no-store",
       redirect:"error"
     }
   );

   if(!res.ok)throw Error("Viewport HTTP");

   const data=await res.json();

   if(
      controller.signal.aborted
      ||generation!==viewportGeneration
   )return;

   if(
      data.type!=="FeatureCollection"
      ||!Array.isArray(data.features)
      ||data.features.length>500
      ||data.navigation_verified!==false
   )throw Error("Invalid viewport response");

   const unique=new Map();

   for(const f of data.features){
     const c=f.geometry?.coordinates;

     if(
       /^osm:node:[0-9]+$/.test(f.id)
       &&f.geometry?.type==="Point"
       &&Array.isArray(c)
       &&c.length===2
       &&c.every(Number.isFinite)
       &&c[0]>=w&&c[0]<=e
       &&c[1]>=s&&c[1]<=n
       &&f.properties?.navigation_verified===false
     ){
       if(!unique.has(f.id))unique.set(f.id,f);
     }
   }

   viewportRecords=[...unique.values()];
   drawPlaces();

   viewportStatus(
     viewportRecords.length+" · "+viewportText(1)
     +(data.truncated?" · "+viewportText(2):"")
     +" · OSM"
   );

 }catch(error){
   if(
     controller.signal.aborted
     ||generation!==viewportGeneration
   )return;

   viewportRecords=[];
   drawPlaces();
   viewportStatus(viewportText(3));
 }
}

window.kurdwaySettlementSearch=()=>records.slice();
const t=i=>(labels[el("language").value]||labels.en)[i];
const norm=x=>String(x).normalize("NFC").toLocaleLowerCase().replace(/ھ/g,"ه");
function drawPlaces(){if(!ready||!map)return;const lang=el("language").value;const data={type:"FeatureCollection",features:viewportRecords.map(f=>({...f,properties:{...f.properties,label:atlasPlaceName(f.properties,lang)}}))};if(!map.getSource("kw-settlements")){const font=map.getStyle().layers.find(l=>l.type==="symbol"&&Array.isArray(l.layout?.["text-font"])&&l.layout["text-font"].every(x=>typeof x==="string"))?.layout["text-font"];map.addSource("kw-settlements",{type:"geojson",data});map.addLayer({id:"kw-settlement-dots",type:"circle",source:"kw-settlements",minzoom:8,paint:{"circle-radius":6,"circle-color":"#425b45","circle-stroke-color":"#fff","circle-stroke-width":1}});if(font)map.addLayer({id:"kw-settlement-labels",type:"symbol",source:"kw-settlements",minzoom:9,layout:{"text-font":font,"text-field":["get","label"],"text-size":12,"text-offset":[0,0.8],"text-anchor":"top"},paint:{"text-color":"#354731","text-halo-color":"#fff","text-halo-width":1.5}});}else map.getSource("kw-settlements").setData(data);}
function render(){el("placesHeading").textContent=t(0);el("loadPlaces").textContent=t(1);const out=el("placesResults");out.replaceChildren();drawPlaces();if(!loaded)return;
const q=norm(el("search").value.trim()),lang=el("language").value;
const matches=records.filter(f=>Object.entries(f.properties).some(([k,v])=>(k.startsWith("name")||k==="alt_name")&&norm(v).includes(q)));
el("placesStatus").textContent=matches.length?matches.length+" · "+t(4):t(3);
for(const f of matches.slice(0,100)){const p=f.properties,b=document.createElement("button");b.textContent=atlasPlaceName(p,lang)+" · "+p.kind;b.onclick=()=>{if(typeof ready!=="undefined"&&ready)map.flyTo({center:f.geometry.coordinates,zoom:12});const a=document.createElement("a");a.href="https://www.openstreetmap.org/node/"+f.id.split(":").pop();a.textContent="OpenStreetMap · unverified";a.target="_blank";a.rel="noopener noreferrer";showOutdoorFeature(f,p.kind||"Settlement");el("profile").append(a);};out.append(b);}
}
async function load(){const g=++generation;loaded=false;records=[];render();el("placesStatus").textContent=t(2);el("loadPlaces").disabled=true;try{const region=el("region").value;const regions=region==="all"?["iq","ir","tr","sy"]:[region];const collected=new Map();for(const r of regions){let after=0;for(let page=0;page<10;page++){const res=await fetch("/api/geography/places?"+new URLSearchParams({region:r,after:String(after),limit:"1000"}),{credentials:"omit",cache:"no-store",redirect:"error"});if(!res.ok)throw Error("HTTP");const data=await res.json();if(!Array.isArray(data.features)||data.features.length>1000)throw Error("invalid");for(const f of data.features){const c=f.geometry?.coordinates;if(/^osm:node:[0-9]+$/.test(f.id)&&Array.isArray(c)&&c.length===2&&c.every(Number.isFinite)&&Math.abs(c[0])<=180&&Math.abs(c[1])<=90&&f.properties)collected.set(f.id,f);}if(!Number.isSafeInteger(data.next_after)||data.next_after<=after)break;after=data.next_after;if(g!==generation)return;}}if(g!==generation)return;records=[...collected.values()];loaded=true;render();}catch{if(g===generation)el("placesStatus").textContent=t(5);}finally{if(g===generation)el("loadPlaces").disabled=false;}}
el("loadPlaces").addEventListener("click",load);el("search").addEventListener("input",render);el("language").addEventListener("change",render);el("region").addEventListener("change",load);el("region").addEventListener("change",scheduleViewport);el("language").addEventListener("change",scheduleViewport);render();if(typeof map!=="undefined"&&map){if(ready){load();scheduleViewport();}else map.once("load",()=>{if(ready){load();scheduleViewport();}});map.on("moveend",scheduleViewport);map.on("click",e=>{if(!map.getLayer("kw-settlement-dots"))return;const hit=map.queryRenderedFeatures(e.point,{layers:["kw-settlement-dots"]})[0];if(hit)showOutdoorFeature(hit,hit.properties.kind||"Settlement");});}
})();