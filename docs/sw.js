/* Light service worker: network-first for both data and app shell so HTML/JS
   versions never go out of sync, with cache fallback when offline. */
const CACHE = "atleti-dev-shell-v39";
const SHELL = [
  "./",
  "./index.html",
  "./styles.css?v=24",
  "./app.js?v=29",
  "./manifest.webmanifest?v=11",
  "./icons/favicon-crest.png?v=10",
  "./icons/icon-192.png?v=10",
  "./icons/icon-512.png?v=10",
  "./icons/icon-maskable-192.png?v=10",
  "./icons/icon-maskable-512.png?v=10",
  "./icons/apple-touch-icon.png?v=10",
  "./icons/og-banner.png?v=3",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => Promise.allSettled(SHELL.map((u) => cache.add(u))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // thumbnails etc. go straight to network
  const swScopePath = self.registration ? new URL(self.registration.scope).pathname : "/";
  if (
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/admin") ||
    url.pathname.startsWith("/dev/api/") ||
    url.pathname.startsWith("/dev/admin")
  ) return;
  if (swScopePath === "/" && (url.pathname === "/dev" || url.pathname.startsWith("/dev/"))) return;

  if (url.pathname.endsWith("/data/highlights.json")) {
    let cacheWrite = Promise.resolve();
    const networkFetch = fetch(req, { cache: "no-store" }).then((res) => {
      if (res && res.ok) {
        const copy = res.clone();
        cacheWrite = caches.open(CACHE).then((c) => c.put(req, copy));
      }
      return res;
    });
    event.waitUntil(networkFetch.then(() => cacheWrite).catch(() => undefined));
    event.respondWith(
      caches.match(req).then((cached) => cached || networkFetch.catch(() => cached))
    );
    return;
  }

  let shellCacheWrite = Promise.resolve();
  const shellFetch = fetch(req, { cache: "no-cache" }).then((res) => {
    if (res && res.ok) {
      const copy = res.clone();
      shellCacheWrite = caches.open(CACHE).then((c) => c.put(req, copy));
    }
    return res;
  });
  event.waitUntil(shellFetch.then(() => shellCacheWrite).catch(() => undefined));
  event.respondWith(
    shellFetch.catch(() =>
      caches.match(req).then((cached) => cached || (req.mode === "navigate" ? caches.match("./index.html") : undefined))
    )
  );
});

self.addEventListener("push", (event) => {
  let payload = {};
  if (event.data) {
    try {
      payload = event.data.json();
    } catch {
      payload = { body: event.data.text() };
    }
  }
  const title = payload.title || "새 경기 하이라이트 등록";
  const body = payload.body || "새로운 경기 하이라이트가 올라왔습니다. 지금 확인해 보세요!";
  const targetUrl = payload.url || self.registration.scope || "./";
  const tag = payload.tag || "atleti-highlight-push";

  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: "./icons/icon-192.png?v=10",
      badge: "./icons/favicon-crest.png?v=10",
      tag,
      renotify: false,
      data: { url: targetUrl },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || self.registration.scope || "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if (client.url.startsWith(targetUrl) && "focus" in client) {
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
      return undefined;
    })
  );
});
