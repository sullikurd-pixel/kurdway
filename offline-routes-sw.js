
'use strict';
const CACHE='kurdway-offline-route-shell-v1',SHELL=['/offline-routes','/offline-routes.js','/offline-routes.css'];
self.addEventListener('install',e=>e.waitUntil((async()=>{const c=await caches.open(CACHE);await c.addAll(SHELL.map(p=>new Request(p,{credentials:'omit',cache:'reload',redirect:'error'})));await self.skipWaiting()})()));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==self.location.origin||u.search||!SHELL.includes(u.pathname))return;e.respondWith((async()=>{try{const r=await fetch(e.request,{credentials:'omit',redirect:'error'});if(r.ok)return r}catch(_){}return await caches.match(u.pathname,{cacheName:CACHE})||Response.error()})())});
