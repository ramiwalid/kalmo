// App shell cache, so the app opens without a connection. API data is not handled here: the
// query cache in IndexedDB holds it, and unsent changes wait there too.
const CACHE = "shell-v1";
const PAGES = ["/", "/log", "/trends", "/solver", "/settings"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      const assets = new Set(["/icon-192.png"]);
      for (const page of PAGES) {
        const res = await fetch(page, { cache: "no-cache" });
        if (!res.ok) throw new Error(`${page}: ${res.status}`);
        const html = await res.clone().text();
        for (const [url] of html.matchAll(/\/_next\/static\/[^"'\\\s)]+/g)) assets.add(url);
        await cache.put(page, res);
      }
      await Promise.all([...assets].map((url) => cache.add(url).catch(() => {})));
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const key of await caches.keys()) if (key !== CACHE) await caches.delete(key);
      await self.clients.claim();
    })(),
  );
});

async function page(request) {
  const cache = await caches.open(CACHE);
  const { pathname } = new URL(request.url);
  try {
    const res = await fetch(request);
    if (res.ok && !res.redirected && PAGES.includes(pathname)) await cache.put(pathname, res.clone());
    return res;
  } catch (error) {
    const hit = (await cache.match(pathname)) ?? (await cache.match("/"));
    if (hit) return hit;
    throw error;
  }
}

async function asset(request) {
  const hit = await caches.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) (await caches.open(CACHE)).put(request, res.clone());
  return res;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return;
  if (request.mode === "navigate") event.respondWith(page(request));
  else if (url.pathname.startsWith("/_next/static/") || url.pathname.endsWith(".png"))
    event.respondWith(asset(request));
});
