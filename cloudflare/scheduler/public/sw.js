const C = "ml-shell-v3", D = "ml-data-v2", SHELL = ["/", "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon-512.png"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(C).then((c) => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((k) => Promise.all(k.filter((x) => x !== C && x !== D).map((x) => caches.delete(x))))); self.clients.claim(); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname.startsWith("/api/data/")) {      // шифрланган маълумот: интернет бор — янгисини олади, йўқ — охирги сақланганини беради
    e.respondWith(fetch(e.request).then((r) => { if (r.ok) { const cp = r.clone(); caches.open(D).then((c) => c.put(u.pathname, cp)); } return r; })
      .catch(async () => { const m = await caches.match(u.pathname, {cacheName: D}); if (!m) return new Response("", {status: 503});
        const h = new Headers(m.headers); h.set("X-From-Cache", "1"); return new Response(await m.arrayBuffer(), {status: 200, headers: h}); }));
    return;
  }
  if (u.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then((r) => { if (r.ok) { const cp = r.clone(); caches.open(C).then((c) => c.put(u.pathname === "/index.html" ? "/" : e.request, cp)); } return r; }).catch(() => caches.match(e.request, {ignoreSearch: true}).then((m) => m || caches.match("/"))));
});
