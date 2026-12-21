const CACHE='va-v4';
const SHELL=['/manifest.webmanifest','/icon.svg','/icon-192.png'];
self.addEventListener('install',e=>{
  e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',e=>{
  e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));
});
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  // 页面与数据：网络优先（保证拿到最新版本）
  if(u.pathname.startsWith('/api/')){ e.respondWith(fetch(e.request)); return; }
  if(u.pathname==='/'||u.pathname.endsWith('.html')){
    e.respondWith(fetch(e.request).then(r=>{
      const c=r.clone(); caches.open(CACHE).then(x=>x.put(e.request,c)); return r;
    }).catch(()=>caches.match(e.request)));
    return;
  }
  if(u.pathname.startsWith('/audio/')) return;
  e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)));
});
