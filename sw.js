const CACHE_NAME = 'shramsaathi-suraksha-v3.2.3';
const ASSETS = [
  './',
  './index.html',
  './css/styles.css?v=3.2.3',
  './js/i18n.js',
  './js/data.js',
  './js/storage.js',
  './js/app.js?v=3.2.3',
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

// Network-first so online users always get the latest update immediately; cache fallback for offline PWA
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res && res.status === 200 && res.type === 'basic') {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
        }
        return res;
      })
      .catch(() => caches.match(event.request).then((c) => c || caches.match('./index.html')))
  );
});
