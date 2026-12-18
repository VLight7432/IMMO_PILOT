const CACHE_NAME = "immopilot-shell-v2";
const BASE_PATH = new URL("./", self.location.href).pathname;
const APP_SHELL = [BASE_PATH, `${BASE_PATH}index.html`];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  event.respondWith(
    fetch(request).catch(() =>
      caches.match(request).then(response => response || caches.match(`${BASE_PATH}index.html`))
    )
  );
});
