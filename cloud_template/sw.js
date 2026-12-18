const C = "ml-shell-v2", D = "ml-data-v1", SHELL = ["./", "index.html", "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(C).then((c) => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((k) => Promise.all(k.filter((x) => x !== C && x !== D).map((x) => caches.delete(x))))); self.clients.claim(); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname.includes("/data/")) {
    if (u.pathname.includes("/data/v/")) return;      // видео катта: кэшланмайди
    e.respondWith(fetch(e.request).then((r) => { if (r.ok) { const cp = r.clone(); caches.open(D).then((c) => c.put(e.request.url, cp)); } return r; })
      .catch(async () => { const m = await caches.match(e.request.url, {cacheName: D}); if (!m) return new Response("", {status: 503});
        const h = new Headers(m.headers); h.set("X-From-Cache", "1"); return new Response(await m.arrayBuffer(), {status: 200, headers: h}); }));
    return;
  }
  e.respondWith(fetch(e.request).then((r) => { const cp = r.clone(); caches.open(C).then((c) => c.put(e.request, cp)); return r; }).catch(() => caches.match(e.request)));
});
