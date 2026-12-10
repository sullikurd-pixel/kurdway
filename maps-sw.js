'use strict';
// Only the public map shell. Never intercept account, API or third-party traffic.
const CACHE='kurdway-map-shell-v20';
const SHELL=['/maps','/maps.css','/maps.js','/smart-navigation.js','/live-navigation.js','/navigation-eta.js','/elevation-navigation.js','/maps-ui.js','/places-ui.js','/route-ui.js','/maps.webmanifest','/favicon.svg'];
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 await cache.addAll(SHELL.map(path=>new Request(path,{cache:'reload',credentials:'omit',redirect:'error'})));
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const key of await caches.keys())if(key.startsWith('kurdway-map-shell-')&&key!==CACHE)await caches.delete(key);
 await self.clients.claim();
})()));
self.addEventListener('fetch',event=>{
 const req=event.request,url=new URL(req.url);
 if(req.method!=='GET'||url.origin!==self.location.origin||!SHELL.includes(url.pathname))return;
 // Accept only numeric asset versions or a map launch query; never cache arbitrary query data.
 if(url.search&&url.pathname!=='/maps'&&!(url.pathname.endsWith('.js')||url.pathname.endsWith('.css')))return;
 if(url.search&&url.pathname!=='/maps'&&!/^\?v=\d+$/.test(url.search))return;
 event.respondWith((async()=>{
 try{const response=await fetch(req,{credentials:'omit',redirect:'error'});if(response.ok)return response;throw Error('Shell unavailable');}catch(error){
 const hit=await caches.match(url.pathname,{cacheName:CACHE});
 return hit||Response.error();
 }
 })());
});
