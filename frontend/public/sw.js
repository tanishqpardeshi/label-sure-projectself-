// Only the offline notice is cached. Private records, photos, sessions and reports stay on the network.
const NOTICE = 'labelsure-notice-v1'
self.addEventListener('install', event => event.waitUntil(caches.open(NOTICE).then(cache => cache.add('/offline.html'))))
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', event => {
  if(event.request.mode === 'navigate' && new URL(event.request.url).pathname === '/') {
    event.respondWith(fetch(event.request).catch(() => caches.match('/offline.html')))
  }
})
