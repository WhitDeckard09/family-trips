/* Unlocks the trip photos. Every file under photos/ on the live site is encrypted
 * (12-byte IV + AES-GCM ciphertext). This service worker fetches it, decrypts it with
 * the key gate.js saved on this phone, and hands the page a normal image. */
'use strict';
const DB = 'ft-lock', STORE = 'keys', SLOT = 'view';
const TYPES = { webp: 'image/webp', jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', gif: 'image/gif', avif: 'image/avif' };
const PHOTOS = new URL('photos/', self.registration.scope).pathname;
let keyP = null;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('message', e => { if (e.data === 'key-changed') keyP = null; });

function readRaw() {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE);
    r.onerror = () => rej(r.error);
    r.onsuccess = () => {
      const g = r.result.transaction(STORE, 'readonly').objectStore(STORE).get(SLOT);
      g.onsuccess = () => res(g.result || null);
      g.onerror = () => rej(g.error);
    };
  });
}
function getKey() {
  if (!keyP) {
    keyP = readRaw().then(raw => {
      if (!raw) throw new Error('locked');
      const bytes = Uint8Array.from(atob(raw), c => c.charCodeAt(0));
      return crypto.subtle.importKey('raw', bytes, 'AES-GCM', false, ['decrypt']);
    });
    keyP.catch(() => { keyP = null; });
  }
  return keyP;
}
async function unlock(request) {
  const url = new URL(request.url);
  const ext = url.pathname.split('.').pop().toLowerCase();
  const r = await fetch(url.href, { credentials: 'same-origin' });
  if (!r.ok) return r;
  const box = new Uint8Array(await r.arrayBuffer());
  let plain;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const key = await getKey();
      plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: box.subarray(0, 12) }, key, box.subarray(12));
      break;
    } catch (e) { keyP = null; }
  }
  if (!plain) return new Response('Locked', { status: 403, headers: { 'Content-Type': 'text/plain' } });
  return new Response(plain, { status: 200, headers: { 'Content-Type': TYPES[ext] || 'application/octet-stream', 'Cache-Control': 'private, max-age=86400' } });
}
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method === 'GET' && url.origin === self.location.origin && url.pathname.startsWith(PHOTOS)) e.respondWith(unlock(e.request));
});
