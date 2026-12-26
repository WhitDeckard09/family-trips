#!/bin/bash
# Turns on the family password for the trip site. Run it once from Terminal:
#   bash ~/Pictures/"Family Trips"/_website/family-trips-site/build/turn-on-password.sh
# 1. Saves the password as a private GitHub secret (you type it; it isn't shown or stored here).
# 2. Adds the lock step to the GitHub build and pushes it, which rebuilds the site locked.
set -e
cd "$(dirname "$0")/.."

echo ""
echo "Step 1 of 2: type the family password, then press Return."
echo "(Nothing shows while you type. That's normal.)"
gh secret set SITE_PASSWORD -R WhitDeckard09/family-trips

echo ""
echo "Step 2 of 2: adding the lock to the site build..."
cat > .github/workflows/publish.yml <<'YML'
# Rebuilds the trip pages from data/site.json and publishes them to GitHub Pages.
# Runs on every push to main (the control center pushes when someone saves a trip).
# Then locks every page and photo behind the family password (build/lock.py).
name: Build and publish the trip site
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: false
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
          cache: npm
          cache-dependency-path: build/package-lock.json
      - run: npm ci --prefix build
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python3 build/build.py _site
      # Lock every page and photo behind the family password (repository secret SITE_PASSWORD).
      - run: pip install cryptography==44.0.0
      - run: python3 build/lock.py _site
        env:
          SITE_PASSWORD: ${{ secrets.SITE_PASSWORD }}
      - uses: actions/upload-pages-artifact@v3
        with:
          path: _site
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v4
YML
git pull --rebase --quiet
git add .github/workflows/publish.yml
git commit --quiet -m "Lock the site behind the family password"
git push --quiet
echo ""
echo "Done! The site is rebuilding with the password now (takes about 2 minutes)."
