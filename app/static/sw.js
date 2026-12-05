/* RailSaathi Service Worker — Low-Network / Tunnel Offline Fallback */
const CACHE_NAME = 'railsaathi-offline-v1';
const CORE_SHELL_ASSETS = [
  '/ui',
  '/static/css/styles.css',
  '/static/js/state.js',
  '/static/js/theme.js',
  '/static/js/auth.js',
  '/static/js/autocomplete.js',
  '/static/js/map.js',
  '/static/js/booking.js',
  '/static/js/train-view.js',
  '/static/js/voice-chat.js',
  '/static/js/utilities.js',
  '/static/js/smart-features.js',
  '/static/js/app.js',
  '/static/manifest.webmanifest',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_SHELL_ASSETS).catch(() => {}))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Network-first with cached fallback for /ui, /static/, and train telemetry GET endpoints
  if (url.pathname === '/ui' || url.pathname.startsWith('/static/') || url.pathname.startsWith('/api/trains/')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => caches.match(req))
    );
  }
});
