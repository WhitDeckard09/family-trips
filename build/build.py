"""Build the whole family-trips site from data/site.json.

usage: python3 build/build.py [out_dir]          (default out_dir: _site)

out_dir gets: index.html (contents), <place>/index.html (what a map badge opens),
<place>/<trip>/index.html (each trip on its own), more/<trip>/index.html (trips with no
badge yet), plus copies of photos/, manage/ and .nojekyll. Runs on GitHub Actions on
every push, so editing data/site.json (the control center does this) rebuilds the site."""
import datetime as dt, html, json, math, shutil, subprocess, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
TEMPLATE = (BUILD / "template.html").read_text()
DATA = json.loads((ROOT / "data/site.json").read_text())
MONTHS = "January February March April May June July August September October November December".split()


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    return 6371 * 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))


def clusters(pts, r=60):
    cs = []
    for p in pts:
        for c in cs:
            if km(c["c"], p) < r:
                c["p"].append(p)
                c["c"] = (sum(x for x, _ in c["p"]) / len(c["p"]), sum(y for _, y in c["p"]) / len(c["p"]))
                break
        else:
            cs.append({"c": p, "p": [p]})
    return sorted(cs, key=lambda c: -len(c["p"]))


def trip_pins(trip):
    if trip.get("pins"):
        return [tuple(p) for p in trip["pins"]]
    pts = [(p["lat"], p["lon"]) for p in trip["photos"] if "lat" in p and "lon" in p]
    cs = clusters(pts)
    keep = [cs[0]["c"]] if cs else []
    for c in cs[1:]:
        if len(c["p"]) >= max(3, len(pts) * .2) and all(km(c["c"], k) > 150 for k in keep):
            keep.append(c["c"])
    return keep[:3]


def trip_dates(trip):
    if trip.get("start") and trip.get("end"):
        return trip["start"], trip["end"]
    ds = sorted({p["t"][:10] for p in trip["photos"] if p.get("t")})
    if not ds:
        today = dt.date.today().isoformat()
        return trip.get("start") or today, trip.get("end") or trip.get("start") or today
    days = [dt.date.fromisoformat(x) for x in ds]
    runs, cur = [], [days[0]]
    for x in days[1:]:
        if (x - cur[-1]).days <= 2:
            cur.append(x)
        else:
            runs.append(cur)
            cur = [x]
    runs.append(cur)
    cnt = Counter(p["t"][:10] for p in trip["photos"] if p.get("t"))
    best = max(runs, key=lambda r: sum(cnt[str(x)] for x in r))
    return trip.get("start") or str(best[0]), trip.get("end") or str(best[-1])


def fmt_coord(pins):
    if not pins:
        return ""
    lat = sum(p[0] for p in pins) / len(pins)
    lon = sum(p[1] for p in pins) / len(pins)
    return f"{abs(lat):.1f}° {'N' if lat >= 0 else 'S'} · {abs(lon):.1f}° {'W' if lon < 0 else 'E'}"


_outline_cache = {}
def outline(spec):
    key = json.dumps(spec, sort_keys=True)
    if key not in _outline_cache:
        out = subprocess.check_output(["node", str(BUILD / "outline.mjs"), key])
        _outline_cache[key] = json.loads(out)
    return json.loads(json.dumps(_outline_cache[key]))


def fitted(map_spec, pins):
    """Outline for a region plus the pins that fall inside it (pins as (lat, lon))."""
    ol = outline({**map_spec, "pins": [[lon, lat] for lat, lon in pins]})
    W, H = map(float, ol["viewBox"].split()[2:])
    keep = [i for i, q in enumerate(ol["pins"]) if 0 <= q[0] <= W and 0 <= q[1] <= H]
    ol["pins"] = [ol["pins"][i] for i in keep]
    return ol, [pins[i] for i in keep]


def photo_fields(p):
    return {k: p[k] for k in ("src", "w", "h", "t", "ph", "ext", "video") if k in p}


def cover_of(trip, src=None):
    want = src or trip.get("cover")
    return next((p for p in trip["photos"] if p["src"] == want), trip["photos"][0] if trip["photos"] else None)


def page(path, data):
    """Fill the template; data = {region, where, coords, outline, cover:{dir,src,w,h,ph,ext}, trips, up?}."""
    ol = data.pop("outline")

    def svg(animated):
        pins = []
        for i, (x, y) in enumerate(ol["pins"]):
            style = f' style="animation-delay:{1.75 + i * .14:.2f}s"' if animated else ""
            pins.append(f'<circle class="ring" cx="{x}" cy="{y}" r="5"{style}/><circle class="pin" cx="{x}" cy="{y}" r="5"{style}/>')
        return f'<svg viewBox="{ol["viewBox"]}" aria-hidden="true"><path class="ol" pathLength="1" d="{ol["d"]}"/>' + "".join(pins) + "</svg>"

    c = data.pop("cover")
    if c:
        ext = c.get("ext", "webp")
        a, b = f'{c["dir"]}{c["src"]}-800.{ext}', f'{c["dir"]}{c["src"]}-1600.{ext}'
        hero = (f'<img src="{b}" srcset="{a} 800w, {b} 1600w" sizes="100vw" width="{c["w"]}" height="{c["h"]}" '
                f'fetchpriority="high" alt="" style="background:url(\'{c["ph"]}\') center/cover">')
        data["cover"] = c["dir"] + c["src"]
    else:
        hero = ""
    data["sample"] = False
    out = (TEMPLATE.replace("__TITLE__", html.escape(data["region"]))
           .replace("__REVEAL_SVG__", svg(True)).replace("__PLATE_SVG__", svg(False))
           .replace("__HERO_IMG__", hero)
           .replace("__DATA_JSON__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))
    f = OUT / path / "index.html"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(out)


def locate_map(pins):
    """Map spec (country, or US state) for a trip with no badge yet, from its GPS."""
    if not pins:
        return {"globe": True}
    lat = sum(p[0] for p in pins) / len(pins); lon = sum(p[1] for p in pins) / len(pins)
    found = json.loads(subprocess.check_output(["node", str(BUILD / "outline.mjs"), json.dumps({"locate": [lon, lat]})]))
    return found or {"globe": True}


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for d in ("photos", "manage"):
        if (ROOT / d).exists():
            shutil.copytree(ROOT / d, OUT / d)
    (OUT / ".nojekyll").write_text("")

    places = {p["slug"]: p for p in DATA["places"]}
    by_place = {}
    for t in DATA["trips"]:
        if not t.get("photos"):
            continue
        t["start"], t["end"] = trip_dates(t)
        by_place.setdefault(t.get("place") if t.get("place") in places else None, []).append(t)
    hub = []

    for pl in DATA["places"]:
        trips = sorted(by_place.get(pl["slug"], []), key=lambda t: t["start"])
        if not trips:
            continue
        all_pins = []
        for t in trips:
            t["_pins"] = trip_pins(t)
            for pin in t["_pins"]:
                if all(km(pin, q) > 40 for q in all_pins):
                    all_pins.append(pin)
        ol, all_pins = fitted(pl["map"], all_pins)
        ctrip = next((t for t in trips if t["slug"] == pl.get("cover", {}).get("trip")), trips[0])
        cp = cover_of(ctrip, pl.get("cover", {}).get("src") if ctrip["slug"] == pl.get("cover", {}).get("trip") else None)
        multi = len(trips) > 1

        def trip_data(t, dir_):
            d = {"title": t["title"], "places": t.get("places", ""), "start": t["start"], "end": t["end"], "dir": dir_,
                 "photos": [photo_fields(p) for p in t["photos"]]}
            if t.get("people"):
                d["people"] = t["people"]
            return d

        tdata = []
        for t in trips:
            d = trip_data(t, f"../photos/{t['slug']}/")
            if multi:
                d["link"] = f"{t['slug']}/index.html"
            tdata.append(d)
        page(pl["slug"], {"region": pl["title"], "where": pl.get("where", ""), "coords": fmt_coord(all_pins), "outline": ol,
                          "cover": {"dir": f"../photos/{ctrip['slug']}/", **photo_fields(cp)} if cp else None, "trips": tdata})

        listing = []
        for t in trips:
            tol, tp = fitted(pl["map"], t["_pins"])
            tc = cover_of(t)
            dir_ = f"../../photos/{t['slug']}/"
            d = {"region": t["title"], "where": (t.get("places") or pl.get("where", "")) if not multi else t.get("places", ""),
                 "coords": fmt_coord(tp or all_pins), "outline": tol,
                 "cover": {"dir": dir_, **photo_fields(tc)} if tc else None, "trips": [trip_data(t, dir_)]}
            if multi:
                d["up"] = {"title": pl["title"], "href": "../index.html"}
            page(f"{pl['slug']}/{t['slug']}", d)
            listing.append({"title": t["title"], "start": t["start"], "n": len(t["photos"]), "path": f"{pl['slug']}/{t['slug']}/"})
        years = sorted({t["start"][:4] for t in trips})
        hub.append({"title": pl["title"], "where": pl.get("where", ""), "href": f"{pl['slug']}/", "trips": len(trips),
                    "n": sum(len(t["photos"]) for t in trips), "years": years[0] if len(years) == 1 else f"{years[0]}–{years[-1]}",
                    "img": f"photos/{ctrip['slug']}/{cp['src']}-800.{cp.get('ext', 'webp')}" if cp else "", "ph": cp["ph"] if cp else "",
                    "list": listing})

    extra = sorted(by_place.get(None, []), key=lambda t: t["start"])
    for t in extra:
        pins = trip_pins(t)
        ol, tp = fitted(locate_map(pins), pins)
        tc = cover_of(t)
        dir_ = f"../../photos/{t['slug']}/"
        page(f"more/{t['slug']}", {"region": t["title"], "where": t.get("places", ""), "coords": fmt_coord(tp or pins), "outline": ol,
                                   "cover": {"dir": dir_, **photo_fields(tc)} if tc else None,
                                   "trips": [{"title": t["title"], "places": t.get("places", ""), "start": t["start"], "end": t["end"],
                                              "dir": dir_, "photos": [photo_fields(p) for p in t["photos"]],
                                              **({"people": t["people"]} if t.get("people") else {})}]})
        hub.append({"title": t["title"], "where": t.get("places") or "No badge on the map yet", "href": f"more/{t['slug']}/", "trips": 1,
                    "n": len(t["photos"]), "years": t["start"][:4],
                    "img": f"photos/{t['slug']}/{tc['src']}-800.{tc.get('ext', 'webp')}" if tc else "", "ph": tc["ph"] if tc else "", "list": []})

    write_hub(hub)
    n_pages = sum(1 for _ in OUT.rglob("index.html"))
    print(f"built {n_pages} pages into {OUT}")


def write_hub(hub):
    def trips_html(h):
        if len(h["list"]) < 2:
            return ""
        li = "".join(f'<li><a href="{x["path"]}index.html"><b>{x["start"][:4]}</b> {html.escape(x["title"])}<i>{x["n"]}</i></a></li>' for x in h["list"])
        return f'<ul class="tl">{li}</ul>'
    cards = "\n".join(
        f'<article class="c"><a class="cv" href="{h["href"]}index.html"><div class="im" style="background-image:url(\'{h["ph"]}\')">'
        f'<img src="{h["img"]}" alt="" loading="lazy"></div><div class="tx"><h2>{html.escape(h["title"])}</h2><p>{html.escape(h["where"])}</p>'
        f'<span>{h["trips"]} trip{"s" if h["trips"] > 1 else ""} · {h["n"]} photos · {h["years"]}</span></div></a>{trips_html(h)}</article>'
        for h in hub)
    total_trips = sum(h["trips"] for h in hub)
    total_n = sum(h["n"] for h in hub)
    years = sorted({y for h in hub for y in h["years"].split("–")})
    span = f"{years[0]}–{years[-1]}" if years else ""
    (OUT / "index.html").write_text((BUILD / "hub.html").read_text()
                                    .replace("__TITLE__", html.escape(DATA.get("site", {}).get("title", "Where We've Been")))
                                    .replace("__SUB__", f"{total_trips} trips, {total_n} photographs, {span}")
                                    .replace("__CARDS__", cards))


if __name__ == "__main__":
    main()
