/* tsm PWA service worker — cache-first shell, network-only for live data.
 *
 * Shell (index.html, tsm_core.js, manifest, icons, seed CSV) is precached so
 * the dashboard opens offline. Every /relay request and every third-party API
 * call goes straight to the network (live situation data must not be cached
 * by the SW layer); each card already degrades gracefully on failure.
 */
"use strict";

const CACHE = "tsm-pwa-v1";
const SHELL = [
  "./",
  "./index.html",
  "./tsm_core.js",
  "./manifest.webmanifest",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) =>
    Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
  ).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  // never cache live data or cross-origin API traffic
  if (url.origin !== location.origin || url.pathname.includes("/relay")) return;

  // same-origin shell: cache-first, refresh in the background
  e.respondWith(
    caches.match(e.request).then((hit) => {
      const fetching = fetch(e.request).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy));
        }
        return res;
      }).catch(() => hit);
      return hit || fetching;
    })
  );
});
