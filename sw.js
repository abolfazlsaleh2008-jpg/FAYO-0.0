'use strict';

const CACHE_PREFIX = 'fayo-pwa-';
const CACHE_NAME = `${CACHE_PREFIX}v15`;
const SHELL_ASSETS = ['./', './index.html'];
const OPTIONAL_ASSETS = [
  './manifest.json',
  './pwa-context.js',
  './icon-192.png',
  './icon-512.png',
  './icon-maskable-192.png',
  './icon-maskable-512.png'
];
const STATIC_ASSETS = [...SHELL_ASSETS, ...OPTIONAL_ASSETS];
const STATIC_PATHS = new Map(
  STATIC_ASSETS.map((asset) => {
    const url = new URL(asset, self.registration.scope);
    return [url.pathname, new Request(url.href)];
  })
);

// On a very slow or half-dead connection a navigation request can hang for a minute.
// When a cached copy of the shell exists, give the network a few seconds and then
// fall back to the cache so the app still opens.
const NAVIGATION_NETWORK_TIMEOUT_MS = 6000;

function fetchWithTimeout(request, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  return fetch(request, { signal: controller.signal }).finally(() => clearTimeout(timer));
}

async function cacheSuccessfulResponse(cache, request, response) {
  if (!response || response.status !== 200 || response.type !== 'basic') return;
  await cache.put(request, response.clone()).catch(() => {});
}

const shellRequestPath = (request) => new URL(request.url).pathname;

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);

    // The application shell is required. If it cannot be fetched, keep the
    // previous worker active instead of activating an incomplete release.
    // 'reload' bypasses the HTTP cache so a new release never stores a stale shell.
    await cache.addAll(SHELL_ASSETS.map((asset) =>
      new Request(new URL(asset, self.registration.scope).href, { cache: 'reload' })));

    // Optional files must not prevent installation if one is temporarily absent.
    await Promise.all(OPTIONAL_ASSETS.map(async (asset) => {
      const request = new Request(new URL(asset, self.registration.scope).href);
      try {
        const response = await fetch(request, { cache: 'reload' });
        await cacheSuccessfulResponse(cache, request, response);
      } catch (_) {
        // The app shell remains usable; the file can be fetched on demand later.
      }
    }));

    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
      .map((key) => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Never cache application/API responses, including same-origin proxies.
  // Only the explicit static asset allowlist below is eligible for caching.
  if (request.mode === 'navigate') {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      const shellRequest = new Request(new URL('./index.html', self.registration.scope).href);
      try {
        const hasCachedShell = Boolean((await cache.match(request)) || (await cache.match(shellRequest)));
        const response = hasCachedShell
          ? await fetchWithTimeout(request, NAVIGATION_NETWORK_TIMEOUT_MS)
          : await fetch(request);
        const scopePath = new URL('./', self.registration.scope).pathname;
        const isShell = url.pathname === scopePath || url.pathname === shellRequestPath(shellRequest);
        if (hasCachedShell && response && response.status >= 500) throw new Error('server error');
        if (isShell && response && response.status === 200 && response.type === 'basic') {
          await cacheSuccessfulResponse(cache, shellRequest, response);
        }
        return response;
      } catch (_) {
        return (await cache.match(request)) || (await cache.match(shellRequest)) || Response.error();
      }
    })());
    return;
  }

  const cacheKey = STATIC_PATHS.get(url.pathname);
  if (!cacheKey) return;

  // HTML/config/manifest must prefer the network so deployments and config
  // changes become visible; the last good copy is only an offline fallback.
  const networkFirst = url.pathname.endsWith('.html') ||
    url.pathname.endsWith('manifest.json') ||
    url.pathname.endsWith('pwa-context.js') ||
    url.pathname === new URL('./', self.registration.scope).pathname;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    if (networkFirst) {
      try {
        const response = await fetch(request);
        await cacheSuccessfulResponse(cache, cacheKey, response);
        return response;
      } catch (_) {
        return (await cache.match(cacheKey)) || Response.error();
      }
    }

    const cached = await cache.match(cacheKey);
    if (cached) return cached;

    try {
      const response = await fetch(request);
      await cacheSuccessfulResponse(cache, cacheKey, response);
      return response;
    } catch (_) {
      return Response.error();
    }
  })());
});
