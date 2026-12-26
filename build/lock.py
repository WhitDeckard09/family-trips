#!/usr/bin/env python3
"""Lock the built site behind the family password.

usage: SITE_PASSWORD=... python3 build/lock.py [out_dir]     (default out_dir: _site)

Runs after build.py on GitHub Actions. The password comes from the repository secret
SITE_PASSWORD; it is never written into the repo or the site.

- Every page (except the control center, which has its own passcode) becomes a small
  password screen that carries the real page encrypted (AES-GCM, key from the password
  via PBKDF2-SHA256, salt and rounds in build/lock.json).
- Every photo under photos/ is encrypted in place (12-byte IV + ciphertext).
- sw.js unlocks the photos in the browser; lock/gate.js is the password screen.
- The control center gets the same screen in "check" mode, so its photo previews work.

Changing the password: update the SITE_PASSWORD secret and re-run the workflow.
Everyone types the new one once. (Changing the salt in lock.json does the same.)
"""
import base64, hashlib, json, os, shutil, sys
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BUILD = Path(__file__).resolve().parent
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
CFG = json.loads((BUILD / "lock.json").read_text())

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:ital,opsz,wght@1,6..96,500&family=Instrument+Sans:wght@400;500&display=swap" rel="stylesheet">')

SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow, noarchive">
<meta name="referrer" content="no-referrer">
<meta name="theme-color" content="#F4EDDF">
<title>Where We\u2019ve Been</title>
{fonts}
<style>html,body{{margin:0;background:#F4EDDF;min-height:100%}}</style>
</head>
<body>
<script id="ft-lock" type="application/json">{cfg}</script>
<script src="{root}lock/gate.js?v={ver}"></script>
<noscript><p style="font-family:system-ui;text-align:center;padding:40px">Turn on JavaScript to open these pages.</p></noscript>
</body>
</html>
"""


def main():
    password = os.environ.get("SITE_PASSWORD", "")
    if not password:
        sys.exit("lock.py: the SITE_PASSWORD secret is not set, so the site was NOT published. "
                 "Add it under Settings > Secrets and variables > Actions, then re-run.")
    salt = base64.b64decode(CFG["salt"])
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, CFG["iter"], 32)
    aes = AESGCM(key)

    def seal(data: bytes) -> bytes:
        iv = os.urandom(12)
        return iv + aes.encrypt(iv, data, None)

    ver = hashlib.sha256((BUILD / "lock" / "gate.js").read_bytes()).hexdigest()[:10]
    (OUT / "lock").mkdir(exist_ok=True)
    shutil.copy(BUILD / "lock" / "gate.js", OUT / "lock" / "gate.js")
    shutil.copy(BUILD / "lock" / "sw.js", OUT / "sw.js")
    (OUT / "lock" / "check.json").write_text(json.dumps({"box": base64.b64encode(seal(b"ok")).decode()}))

    pages = photos = 0
    for f in sorted(OUT.rglob("*.html")):
        rel = f.relative_to(OUT)
        root = "../" * (len(rel.parts) - 1)
        if rel.parts[0] == "manage":
            # Control center: keep it as is, add the screen in check mode (no page content to hide).
            src = f.read_text()
            cfg = json.dumps({"root": root, "salt": CFG["salt"], "iter": CFG["iter"]})
            inject = f'<script id="ft-lock" type="application/json">{cfg}</script>\n<script src="{root}lock/gate.js?v={ver}"></script>\n'
            src = src.replace("<body>", "<body>\n" + inject, 1)
            src = src.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
            f.write_text(src)
            continue
        box = base64.b64encode(seal(f.read_bytes())).decode()
        cfg = json.dumps({"root": root, "salt": CFG["salt"], "iter": CFG["iter"], "payload": box})
        f.write_text(SHELL.format(fonts=FONTS, cfg=cfg, root=root, ver=ver))
        pages += 1

    if (OUT / "photos").exists():
        for f in (OUT / "photos").rglob("*"):
            if f.is_file():
                f.write_bytes(seal(f.read_bytes()))
                photos += 1

    print(f"lock.py: locked {pages} pages and {photos} photo files")


if __name__ == "__main__":
    main()
