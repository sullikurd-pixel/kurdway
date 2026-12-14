'use strict';
const PREFIX='kurdway-offline-route-shell-';
const CACHE=PREFIX+'v2';
const SHELL=['/offline-routes','/offline-routes.js','/offline-routes.css'];

self.addEventListener('install',event=>event.waitUntil((async()=>{
    const cache=await caches.open(CACHE);
    await cache.addAll(SHELL.map(path=>new Request(path,{
        credentials:'omit',cache:'reload',redirect:'error'
    })));
    await self.skipWaiting();
})()));

self.addEventListener('activate',event=>event.waitUntil((async()=>{
    const cache=await caches.open(CACHE);
    for(const path of SHELL){
        if(!await cache.match(path))throw Error('Missing offline resource');
    }
    await self.clients.claim();
    // Only retire the previous public shell after a complete replacement.
    await caches.delete(PREFIX+'v1');
})()));

self.addEventListener('fetch',event=>{
    const url=new URL(event.request.url);
    if(event.request.method!=='GET'||url.origin!==self.location.origin||
       url.search||!SHELL.includes(url.pathname))return;
    event.respondWith((async()=>{
        try{
            const response=await fetch(event.request,{credentials:'omit',redirect:'error'});
            if(response.ok)return response;
        }catch{/* The installed shell can be used without a network. */}
        return await caches.match(url.pathname,{cacheName:CACHE})||Response.error();
    })());
});
