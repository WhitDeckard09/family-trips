// usage: node outline.mjs '<json spec>'  -> prints {viewBox,d,pins}
//   spec: {states:[fips], countries:[iso numeric], bbox:[w,s,e,n]?, pins:[[lon,lat]], W?, H?}
//         {globe:true, pins}            -> a simple globe outline (trip with no GPS and no badge)
//         {locate:[lon,lat]}            -> {states:[fips]} if in the US, else {countries:[iso]}, else null
import fs from 'node:fs';
import { feature, merge } from 'topojson-client';
import { geoPath, geoTransverseMercator, geoCentroid, geoContains, geoOrthographic } from 'd3-geo';
const spec = JSON.parse(process.argv[2]);
const load = f => JSON.parse(fs.readFileSync(new URL(`./node_modules/${f}`, import.meta.url)));
const pad = id => String(id).padStart(3, '0');
if (spec.locate) {
  const us = load('us-atlas/states-10m.json');
  const st = feature(us, us.objects.states).features.find(f => geoContains(f, spec.locate));
  if (st) { console.log(JSON.stringify({ states: [String(st.id).padStart(2, '0')] })); process.exit(0); }
  const w = load('world-atlas/countries-50m.json');
  const c = feature(w, w.objects.countries).features.find(f => geoContains(f, spec.locate));
  console.log(JSON.stringify(c ? { countries: [pad(c.id)], ...(c.id === '250' ? { bbox: [-6, 41, 10, 52] } : {}) } : null));
  process.exit(0);
}
const W = spec.W || 600, H = spec.H || 440;
let d, proj;
if (spec.globe) {
  const c = spec.pins?.[0] || [0, 20];
  proj = geoOrthographic().rotate([-c[0], -c[1]]).fitExtent([[10, 10], [W - 10, H - 10]], { type: 'Sphere' });
  const w = load('world-atlas/countries-110m.json');
  const path = geoPath(proj).digits(1);
  d = path({ type: 'Sphere' }) + path(merge(w, w.objects.countries.geometries));
} else {
  const feats = [];
  if (spec.states?.length) {
    const us = load('us-atlas/states-10m.json');
    feats.push({ type: 'Feature', geometry: merge(us, us.objects.states.geometries.filter(g => spec.states.includes(String(g.id).padStart(2, '0')))) });
  }
  if (spec.countries?.length) {
    const w = load('world-atlas/countries-50m.json');
    const f = { type: 'Feature', geometry: merge(w, w.objects.countries.geometries.filter(g => spec.countries.includes(pad(g.id)))) };
    if (spec.bbox) {
      const [a, b, c2, e] = spec.bbox;
      f.geometry.coordinates = f.geometry.coordinates.filter(poly => { const [x, y] = geoCentroid({ type: 'Polygon', coordinates: poly }); return x >= a && x <= c2 && y >= b && y <= e; });
    }
    feats.push(f);
  }
  const fc = { type: 'FeatureCollection', features: feats };
  const [[x0], [x1]] = geoPath().bounds(fc);
  proj = geoTransverseMercator().rotate([-(x0 + x1) / 2, 0]).fitExtent([[10, 10], [W - 10, H - 10]], fc);
  const path = geoPath(proj).digits(1);
  d = fc.features.map(f => path(f)).join('');
}
const pins = (spec.pins || []).map(p => proj(p)).filter(Boolean).map(p => p.map(v => Math.round(v * 10) / 10));
console.log(JSON.stringify({ viewBox: `0 0 ${W} ${H}`, d, pins }));
