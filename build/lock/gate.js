/* Family password screen for the trip site.
 *
 * Every page on the live site is encrypted (AES-GCM). This script asks for the family
 * password once, keeps the unlocked key on this phone (IndexedDB), and from then on
 * opens pages straight away. Photos are encrypted too; sw.js (a service worker) unlocks
 * them as they load, using the same saved key.
 *
 * Page mode: <script id="ft-lock" type="application/json">{"root","salt","iter","payload"}</script>
 * Check mode (control center): same config without "payload"; it only makes sure this
 * phone is unlocked, then gets out of the way.
 */
(function () {
  'use strict';
  var CFG = JSON.parse(document.getElementById('ft-lock').textContent);
  var ROOT = new URL(CFG.root, location.href);
  var DB = 'ft-lock', STORE = 'keys', SLOT = 'view';

  var unb64 = function (s) { var b = atob(s), u = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return u; };
  var b64 = function (buf) { var u = new Uint8Array(buf), s = ''; for (var i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };

  /* ---------- saved key (IndexedDB, shared with sw.js) ---------- */
  function db() {
    return new Promise(function (res, rej) {
      var r = indexedDB.open(DB, 1);
      r.onupgradeneeded = function () { r.result.createObjectStore(STORE); };
      r.onsuccess = function () { res(r.result); };
      r.onerror = function () { rej(r.error); };
    });
  }
  function idb(mode, fn) {
    return db().then(function (d) {
      return new Promise(function (res, rej) {
        var tx = d.transaction(STORE, mode), req = fn(tx.objectStore(STORE));
        tx.oncomplete = function () { res(req && req.result); };
        tx.onerror = function () { rej(tx.error); };
      });
    });
  }
  var loadKey = function () { return idb('readonly', function (s) { return s.get(SLOT); }).catch(function () { return null; }); };
  var saveKey = function (raw) { return idb('readwrite', function (s) { return s.put(raw, SLOT); }); };
  var dropKey = function () { return idb('readwrite', function (s) { return s.delete(SLOT); }).catch(function () {}); };

  /* ---------- crypto ---------- */
  function derive(pass) {
    var enc = new TextEncoder().encode(pass.normalize('NFC'));
    return crypto.subtle.importKey('raw', enc, 'PBKDF2', false, ['deriveBits']).then(function (base) {
      return crypto.subtle.deriveBits({ name: 'PBKDF2', salt: unb64(CFG.salt), iterations: CFG.iter, hash: 'SHA-256' }, base, 256);
    }).then(b64);
  }
  function decrypt(rawB64, boxB64) {
    var box = unb64(boxB64);
    return crypto.subtle.importKey('raw', unb64(rawB64), 'AES-GCM', false, ['decrypt']).then(function (k) {
      return crypto.subtle.decrypt({ name: 'AES-GCM', iv: box.subarray(0, 12) }, k, box.subarray(12));
    });
  }
  function secret() {   // what proves the key is right: this page's own content, or a tiny check file
    if (CFG.payload) return Promise.resolve(CFG.payload);
    return fetch(new URL('lock/check.json', ROOT), { cache: 'no-cache' }).then(function (r) { return r.json(); }).then(function (j) { return j.box; });
  }

  /* ---------- photo unlocker ---------- */
  function ensureWorker() {
    if (!('serviceWorker' in navigator)) return Promise.resolve();
    return navigator.serviceWorker.register(new URL('sw.js', ROOT).href, { scope: ROOT.pathname }).then(function () {
      if (navigator.serviceWorker.controller) return;
      return new Promise(function (res) {
        navigator.serviceWorker.addEventListener('controllerchange', res, { once: true });
        setTimeout(res, 5000);
      });
    }).then(function () {
      if (navigator.serviceWorker.controller) { try { navigator.serviceWorker.controller.postMessage('key-changed'); } catch (e) {} return; }
      // Still not in charge of this page (rare): one reload fixes it.
      try { if (!sessionStorage.getItem('ft.reloaded')) { sessionStorage.setItem('ft.reloaded', '1'); location.reload(); return new Promise(function () {}); } } catch (e) {}
    }).catch(function () {});
  }

  /* ---------- open ---------- */
  function show(raw, plain) {
    return ensureWorker().then(function () {
      try { sessionStorage.removeItem('ft.reloaded'); } catch (e) {}
      if (!CFG.payload) { var o = document.getElementById('ft-gate'); if (o) o.remove(); document.documentElement.style.overflow = ''; return; }
      var html = new TextDecoder().decode(plain);
      document.open(); document.write(html); document.close();
    });
  }
  function tryKey(raw) {
    return secret().then(function (box) { return decrypt(raw, box); });
  }

  /* ---------- the screen ---------- */
  var CSS = '' +
    '#ft-gate{position:fixed;inset:0;z-index:2147483000;background:#F4EDDF;color:#16202C;display:flex;align-items:center;justify-content:center;' +
    'padding:max(24px,env(safe-area-inset-top)) 24px max(24px,env(safe-area-inset-bottom));font-family:"Instrument Sans",system-ui,-apple-system,sans-serif;-webkit-font-smoothing:antialiased}' +
    '#ft-gate *{box-sizing:border-box}' +
    '#ft-gate .card{width:100%;max-width:360px;text-align:center}' +
    '#ft-gate .mark{width:56px;height:56px;margin:0 auto 22px;display:block}' +
    '#ft-gate h1{font-family:"Bodoni Moda",Georgia,serif;font-style:italic;font-weight:500;font-size:40px;line-height:1.05;margin:0 0 10px;letter-spacing:-.01em}' +
    '#ft-gate p{margin:0 0 28px;font-size:16px;line-height:1.5;color:#5C6470}' +
    '#ft-gate label{display:block;text-align:left;font-size:13px;font-weight:500;letter-spacing:.06em;text-transform:uppercase;color:#5C6470;margin:0 0 8px}' +
    '#ft-gate input[type=password]{width:100%;height:54px;border:1px solid #D9CCB3;border-radius:14px;background:#FBF7EF;padding:0 16px;font:inherit;font-size:18px;color:#16202C;outline:none}' +
    '#ft-gate input[type=password]:focus{border-color:#B08A3E;box-shadow:0 0 0 3px rgba(176,138,62,.2)}' +
    '#ft-gate button{width:100%;height:54px;margin-top:14px;border:0;border-radius:14px;background:#16202C;color:#F6F0E4;font:inherit;font-size:17px;font-weight:500;cursor:pointer}' +
    '#ft-gate button[disabled]{opacity:.6}' +
    '#ft-gate .err{min-height:22px;margin:12px 0 0;font-size:15px;color:#A2402E}' +
    '#ft-gate .note{margin:18px 0 0;font-size:14px;color:#6B7280}' +
    '#ft-gate .u{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}';

  function gate(message) {
    var old = document.getElementById('ft-gate'); if (old) old.remove();
    var st = document.getElementById('ft-gate-css');
    if (!st) { st = document.createElement('style'); st.id = 'ft-gate-css'; st.textContent = CSS; document.head.appendChild(st); }
    var el = document.createElement('div'); el.id = 'ft-gate';
    el.innerHTML =
      '<form class="card" autocomplete="on">' +
      '<svg class="mark" viewBox="0 0 56 56" aria-hidden="true"><circle cx="28" cy="28" r="26" fill="none" stroke="#B08A3E" stroke-width="1.5"/>' +
      '<path d="M28 15c-5.5 0-9.5 4.2-9.5 9.4 0 7 9.5 16.6 9.5 16.6s9.5-9.6 9.5-16.6C37.5 19.2 33.5 15 28 15z" fill="none" stroke="#16202C" stroke-width="1.6"/>' +
      '<circle cx="28" cy="24.5" r="3.2" fill="#B08A3E"/></svg>' +
      '<h1>Where We\u2019ve Been</h1>' +
      '<p>These pages are just for family.<br>Enter the password to come in.</p>' +
      '<input class="u" type="text" name="username" autocomplete="username" value="Deckard family" tabindex="-1" aria-hidden="true">' +
      '<label for="ft-pass">Family password</label>' +
      '<input id="ft-pass" type="password" name="password" autocomplete="current-password" autocapitalize="off" autocorrect="off" spellcheck="false" required>' +
      '<button type="submit">Open</button>' +
      '<div class="err" role="alert"></div>' +
      '<div class="note">You\u2019ll only need to do this once on this phone.</div>' +
      '</form>';
    document.documentElement.style.overflow = 'hidden';
    (document.body || document.documentElement).appendChild(el);
    var form = el.querySelector('form'), pass = el.querySelector('#ft-pass'), btn = el.querySelector('button'), err = el.querySelector('.err');
    if (message) err.textContent = message;
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!pass.value) return;
      err.textContent = ''; btn.disabled = true; btn.textContent = 'Opening\u2026';
      var raw;
      derive(pass.value).then(function (r) { raw = r; return tryKey(raw); })
        .then(function (plain) {
          return saveKey(raw).catch(function () {}).then(function () {
            try { if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); } catch (e) {}
            return show(raw, plain);
          });
        })
        .catch(function () {
          btn.disabled = false; btn.textContent = 'Open';
          err.textContent = 'That\u2019s not it. Try again.';
          pass.select();
        });
    });
    setTimeout(function () { try { pass.focus({ preventScroll: true }); } catch (e) {} }, 50);
  }

  function boot() {
    loadKey().then(function (raw) {
      if (!raw) return gate();
      return tryKey(raw).then(function (plain) { return show(raw, plain); }, function () {
        return dropKey().then(function () { gate(); });   // password was changed since this phone saved it
      });
    }).catch(function () { gate(); });
  }

  if (!window.crypto || !crypto.subtle || !window.indexedDB) {
    var go = function () { gate(); var e = document.querySelector('#ft-gate .err'); if (e) e.textContent = 'This browser can\u2019t open these pages. Try Safari or Chrome.'; };
    document.body ? go() : document.addEventListener('DOMContentLoaded', go);
    return;
  }
  if (!CFG.payload && !document.body) document.addEventListener('DOMContentLoaded', boot); else boot();
})();
