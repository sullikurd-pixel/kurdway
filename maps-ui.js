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
 const guide={
  en:{title:'Help',close:'Close',map:'Tap a mountain on the map or choose one in Explore.',profile:'Tap Start on the mountain card. You can check its height, photo and route information first.',plan:'Choose a starting point on the map or use your GPS. The planner will try to calculate the outward and return routes.'},
  ckb:{title:'یارمەتی',close:'داخستن',map:'دەست لە چیایەک لەسەر نەخشە بدە یان لە بەشی گەڕان چیایەک هەڵبژێرە.',profile:'لە کارتی چیا دەست لە دەستپێکردن بدە. دەتوانیت سەرەتا بەرزی، وێنە و زانیاریی ڕێگا ببینیت.',plan:'خاڵی دەستپێک لەسەر نەخشە هەڵبژێرە یان GPS بەکاربهێنە. پلاندانەر هەوڵ دەدات ڕێگای چوون و گەڕانەوە هەژمار بکات.'},
  ku:{title:'Alîkarî',close:'Bigire',map:'Li çiyayekî li ser nexşeyê bitikîne an ji beşa keşifê yekî hilbijêre.',profile:'Li qerta çiya li Destpêkê bitikîne. Tu dikarî pêşî bilindahî, wêne û agahiyên rê bibînî.',plan:'Xala destpêkê li ser nexşeyê hilbijêre an GPS bikar bîne. Plansaz dê hewl bide rêya çûn û vegerê hesab bike.'}
 };
 const help=document.getElementById('mapHelp');
 const dialog=document.getElementById('mapHelpDialog');
 const language=document.getElementById('language');
 function renderHelp(){
  const words=guide[language.value]||guide.en;
  const panel=document.body.dataset.mapPanel;
  help.textContent=words.title;
  document.getElementById('mapHelpTitle').textContent=words.title;
  document.getElementById('mapHelpClose').textContent=words.close;
  document.getElementById('mapHelpText').textContent=panel==='profile'?words.profile:panel==='planPanel'?words.plan:words.map;
 }
 help.onclick=()=>{renderHelp();dialog.showModal();};
 language.addEventListener('change',renderHelp);
 renderHelp();
 const status=document.getElementById('shellStatus');
 if(!window.isSecureContext||!('serviceWorker' in navigator)){
 status.textContent='Offline app shell unavailable on this connection. Maps are not downloaded.';return;
 }
 navigator.serviceWorker.register('/maps-sw.js',{scope:'/maps'}).then(()=>{
 status.textContent='App shell registered. Offline maps are not downloaded.';
 }).catch(()=>{status.textContent='App shell registration failed. Offline maps are not downloaded.';});
})();
