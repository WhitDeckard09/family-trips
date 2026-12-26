# Where We've Been: family trip pages

Live site: https://whitdeckard09.github.io/family-trips/
Control center (family edits trips here): https://whitdeckard09.github.io/family-trips/manage/

## How it works
- `data/site.json` holds every place (one per map badge) and every trip with its photos. It's the only thing that changes when someone saves in the control center.
- `photos/<trip>/` holds each photo twice (800 and 1600 px wide), as WebP (or JPEG from some iPhones).
- On every push, GitHub Actions runs `build/build.py`, which builds all the pages from the data file and publishes them to GitHub Pages (about 2 minutes).
- `manage/` is the control center. `manage/key.json` is the GitHub key, locked with the family passcode. To change the passcode or replace an expired key, open `manage/#setup`.

## Page addresses (these are on the NFC stickers, don't rename the place slugs)
- Place pages: `/<place>/` (california, wyoming, texas, game-days, carolinas, gulf-coast, miami-bahamas, new-england, mid-atlantic, iceland, england, france, denmark)
- Each trip on its own: `/<place>/<trip>/`
- Trips with no badge yet: `/more/<trip>/`

## Build locally
    npm ci --prefix build
    python3 build/build.py _site

## Family password
The live site is locked: every page and photo is encrypted when GitHub builds it
(`build/lock.py`), using the repository secret `SITE_PASSWORD`. The first visit on a phone
shows a password screen (`build/lock/gate.js`); after that the phone remembers it.
Photos are unlocked in the browser by `build/lock/sw.js`.
To change the password: Settings > Secrets and variables > Actions > SITE_PASSWORD, then
re-run the "Build and publish" workflow. Everyone types the new one once.
Note: this repo itself is public, so the original photos here are not hidden.
