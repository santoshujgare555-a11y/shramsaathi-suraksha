const CACHE_NAME = 'shramsaathi-suraksha-v3.4.0';
const ASSETS = [
  './',
  './index.html',
  './css/styles.css?v=3.4.0',
  './js/config.js?v=3.4.0',
  './js/i18n.js',
  './js/data.js',
  './js/storage.js',
  './js/app.js?v=3.4.0',
  './manifest.webmanifest',
  './assets/app-logo.jpg',
  './assets/logo.svg',
  './assets/poster.jpg',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

// Network-first so online users always get the latest update immediately; safe cache fallback for offline PWA
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const reqUrl = new URL(event.request.url);
  if (reqUrl.origin !== self.location.origin) return;

  const isNav = event.request.mode === 'navigate'
    || (event.request.headers.get('accept') || '').includes('text/html');

  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res && res.status === 200 && res.type === 'basic') {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
        }
        return res;
      })
      .catch(() => caches.match(event.request).then((cached) => {
        if (cached) return cached;
        if (isNav) return caches.match('./index.html');
        return new Response('Offline', { status: 503, statusText: 'Offline' });
      }))
  );
});
