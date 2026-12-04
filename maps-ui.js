'use strict';
(()=>{
 const choice=document.getElementById('activityChoice');
 choice.onchange=()=>{const b=[...document.querySelectorAll('[data-activity]')].find(x=>x.dataset.activity===choice.value);if(b)b.click();};
 document.getElementById('quickPlan').onclick=()=>{document.getElementById('planPanel').classList.remove('mountain-plan');openPanel('planPanel');};
 document.getElementById('quickFilter').onclick=()=>openPanel(document.getElementById('explorePanel').hidden?'explorePanel':null);
 document.getElementById('quickLocate').onclick=()=>{if(!nearbyEnabled){openPanel('explorePanel');document.getElementById('nearbyExplore').open=true;return;}if(nearbyPosition&&ready){map.easeTo({center:nearbyPosition,zoom:Math.max(11,map.getZoom())});}else{locateNearby();openPanel('explorePanel');document.getElementById('nearbyExplore').open=true;}};
 const root=document.documentElement, theme=document.getElementById('themeChoice');
 const media=window.matchMedia('(prefers-color-scheme: dark)');
 function apply(){
 const choice=theme.value;
 root.dataset.theme=choice==='system'?(media.matches?'dark':'light'):choice;
 try{localStorage.setItem('kurdway-map-theme',choice);}catch(e){}
 }
 try{const saved=localStorage.getItem('kurdway-map-theme');if(['system','light','dark'].includes(saved))theme.value=saved;}catch(e){}
 document.getElementById('closeLayers').onclick=()=>openPanel(null);
 theme.addEventListener('change',()=>{apply();openPanel(null);});
 for(const id of ['flat','relief','terrain','reset','fullscreen'])document.getElementById(id).addEventListener('click',()=>openPanel(null));
 if(media.addEventListener)media.addEventListener('change',apply);
 else if(media.addListener)media.addListener(apply);
 apply();
 const status=document.getElementById('shellStatus');
 if(!window.isSecureContext||!('serviceWorker' in navigator)){
 status.textContent='Offline app shell unavailable on this connection. Maps are not downloaded.';return;
 }
 navigator.serviceWorker.register('/maps-sw.js',{scope:'/maps'}).then(()=>{
 status.textContent='App shell registered. Offline maps are not downloaded.';
 }).catch(()=>{status.textContent='App shell registration failed. Offline maps are not downloaded.';});
})();
