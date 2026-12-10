"""Collect record high / record low temperatures from Wikipedia weather boxes."""
import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
OUT = ROOT / "data" / "climate.json"
OUT_AVG = ROOT / "data" / "climate_avg.json"
API = "https://en.wikipedia.org/w/api.php"
UA = "ClimateSwingMap/1.0 (static educational map; github.com/little-burky/climate-project)"
ARTICLE_SECONDS = 25 * 60  # plus TEMPLATE_SECONDS = ~30 min total
TEMPLATE_SECONDS = 5 * 60
DELAY = 1.0  # anonymous API use is rate-limited per IP; 0.3 s tripped HTTP 429
CACHE_ONLY = False  # --cache-only: stop at the first uncached request instead of fetching


class CacheMiss(Exception):
    pass


def api(params):
    """GET the MediaWiki API with on-disk caching of the raw response."""
    params = dict(params, format="json", formatversion="2", maxlag="5")
    query = urllib.parse.urlencode(sorted(params.items()))
    path = CACHE / (hashlib.sha1(query.encode()).hexdigest() + ".json")
    if path.exists():
        return json.loads(path.read_text())
    if CACHE_ONLY:
        raise CacheMiss(query[:80])
    for attempt in range(8):
        wait = 5 * (attempt + 1)
        try:
            req = urllib.request.Request(API + "?" + query, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read().decode()
            data = json.loads(body)
            if "error" in data:  # maxlag, ratelimited, ...: retry, and never cache an error reply
                raise RuntimeError("API error " + data["error"].get("code", "?"))
            break
        except urllib.error.HTTPError as e:  # 429: Wikipedia's per-IP limit says how long to wait
            retry_after = e.headers.get("Retry-After", "")
            if retry_after.isdigit():
                wait = int(retry_after) + 1
            print("retry", attempt, e, "wait", wait, file=sys.stderr)
            time.sleep(wait)
        except Exception as e:  # network hiccup or lag: back off and retry
            print("retry", attempt, e, file=sys.stderr)
            time.sleep(wait)
    else:
        raise RuntimeError("API failed: " + query)
    time.sleep(DELAY)
    CACHE.mkdir(exist_ok=True)
    path.write_text(body)
    return data

NUM = r"([-−–]?\s*\d+(?:\.\d+)?)"


def _num(s):
    return float(re.sub(r"\s", "", s).replace("−", "-").replace("–", "-"))


MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"


def _first_box(text):
    """Text of the first {{Weather box ...}} (to the next box start), else the whole text."""
    starts = [m.start() for m in re.finditer(r"\{\{\s*weather\s*box", text, re.I)]
    if not starts:
        return text
    end = starts[1] if len(starts) > 1 else len(text)
    return text[starts[0]:end]


def _values(box, period, kind):
    """Record values in C for a period regex ('year' or months) from C, else F params."""
    for unit in ("C", "F"):
        pat = r"\|\s*(?:" + period + r")\s+record\s+" + kind + r"\s+" + unit + r"\s*=\s*" + NUM
        vals = [_num(v) for v in re.findall(pat, box, re.I)]
        if vals:
            return [v if unit == "C" else round((v - 32) * 5 / 9, 1) for v in vals]
    return []


def parse_records(text):
    """Return (record_high_c, record_low_c) from the first weather box, or (None, None)."""
    box = _first_box(text)
    out = []
    for kind, pick in (("high", max), ("low", min)):
        vals = _values(box, "year", kind) or _values(box, MONTHS, kind)
        out.append(pick(vals) if vals else None)
    return tuple(out)


def parse_averages(text):
    """(warmest month's mean high, coldest month's mean low) in C from the first weather box,
    or (None, None) unless all 12 months have both. Like records, each kind uses C params, else F."""
    box = _first_box(text)
    out = []
    for kind, pick in (("high", max), ("low", min)):
        for unit in ("C", "F"):
            vals = []
            for mon in MONTHS.split("|"):
                m = re.search(r"\|\s*" + mon + r"\s+" + kind + r"\s+" + unit + r"\s*=\s*" + NUM, box, re.I)
                if m:
                    v = _num(m.group(1))
                    vals.append(v if unit == "C" else round((v - 32) * 5 / 9, 1))
            if len(vals) == 12:
                out.append(pick(vals))
                break
        else:
            return None, None
    return tuple(out)


US_STATES = set("""Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia
Hawaii Idaho Illinois Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota
Mississippi Missouri Montana Nebraska Nevada Ohio Oklahoma Oregon Pennsylvania Tennessee Texas Utah Vermont
Virginia Washington Wisconsin Wyoming""".split()) | {
    "New Hampshire", "New Jersey", "New Mexico", "New York (state)", "North Carolina", "North Dakota",
    "Rhode Island", "South Carolina", "South Dakota", "West Virginia", "Georgia (U.S. state)", "Washington (state)"}
REGION = re.compile(r"^(geography|climate) of |\b(county|state|province|region|oblast|prefecture|district|governorate)\b"
                    r"(,|$)", re.I)


def is_region(title):
    """True for pages about an area (state, county, country geography), whose records mix many stations."""
    return title in US_STATES or bool(REGION.search(title))


def make_record(name, lat, lon, high, low):
    """Build an output record, or None if it is junk."""
    if None in (lat, lon, high, low) or is_region(name):
        return None
    swing = round(high - low, 1)
    if not 0 < swing <= 120:
        return None
    return {
        "name": name,
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "record_high_c": high,
        "record_low_c": low,
        "swing_c": swing,
        "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(name.replace(" ", "_")),
    }


def make_avg_record(name, lat, lon, high, low):
    """Like make_record, for the average swing (warmest-month mean high - coldest-month mean low)."""
    r = make_record(name, lat, lon, high, low)
    if r is None:
        return None
    return {"name": r["name"], "lat": r["lat"], "lon": r["lon"], "avg_high_c": high, "avg_low_c": low,
            "avg_swing_c": r["swing_c"], "url": r["url"]}


def climate_templates(text):
    """Names of transcluded climate sub-templates, e.g. 'Yakutsk weatherbox'."""
    names = []
    for m in re.finditer(r"\{\{\s*([^{}|\n]+?)\s*[|}]", text):
        n = m.group(1)
        low = n.lower()
        if re.fullmatch(r"weather\s*box", low):
            continue
        if ("weather" in low or "climate" in low) and n not in names:
            names.append(n)
    return names


def embedded_titles():
    """All articles that (directly or via a sub-template) use Template:Weather box."""
    titles, cont = [], {}
    while True:
        d = api(dict(action="query", list="embeddedin", eititle="Template:Weather box",
                     einamespace="0", eilimit="500", **cont))
        titles += [p["title"] for p in d["query"]["embeddedin"]]
        if "continue" not in d:
            return titles
        cont = {"eicontinue": d["continue"]["eicontinue"]}


def fetch_pages(titles, coords=True):
    """Yield (title, wikitext, (lat, lon) or None) for up to 50 titles."""
    params = dict(action="query", prop="revisions|coordinates" if coords else "revisions",
                  rvprop="content", rvslots="main", titles="|".join(titles))
    if coords:
        params["colimit"] = "max"
    if not coords:
        params["redirects"] = "1"
    pages, cont, alias = {}, {}, {}
    while True:  # large batches may be split across continuations
        d = api(dict(params, **cont))
        q = d.get("query", {})
        for m in q.get("normalized", []) + q.get("redirects", []):
            # accumulate: several requested names may resolve to one page (and chain normalize -> redirect)
            alias.setdefault(m["to"], []).extend(alias.get(m["from"], []) + [m["from"]])
        for p in q.get("pages", []):
            cur = pages.setdefault(p["title"], {})
            if p.get("revisions"):
                cur["text"] = p["revisions"][0]["slots"]["main"].get("content", "")
            if p.get("coordinates"):
                cur["coord"] = (p["coordinates"][0]["lat"], p["coordinates"][0]["lon"])
        if "continue" not in d:
            break
        cont = dict(d["continue"])
    for t, p in pages.items():
        for name in [t] + alias.get(t, []):  # also yield under each requested name
            yield name, p.get("text", ""), p.get("coord")


def batches(items, n=50):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--minutes", type=float, default=ARTICLE_SECONDS / 60,
                    help="article-phase budget; cached batches cost ~nothing, so a rerun resumes")
    ap.add_argument("--cache-only", action="store_true", help="no network: stop at the first uncached request")
    a = ap.parse_args()
    global CACHE_ONLY
    CACHE_ONLY = a.cache_only
    article_seconds = a.minutes * 60
    start = time.time()
    titles = embedded_titles()
    print(len(titles), "candidate pages", file=sys.stderr)
    records, pending, avgs = {}, {}, {}  # pending: template title -> [(article, coord)]
    for i, batch in enumerate(batches(titles)):
        if time.time() - start > article_seconds:
            print("time cap hit at batch", i, file=sys.stderr)
            break
        try:
            pages = list(fetch_pages(batch))
        except CacheMiss:
            print("cache ends at batch", i, file=sys.stderr)
            break
        for title, text, coord in pages:
            rec = make_avg_record(title, *(coord or (None, None)), *parse_averages(text))
            if rec:
                avgs[title] = rec
            high, low = parse_records(text)
            if high is not None and low is not None:
                rec = make_record(title, *(coord or (None, None)), high, low)
                if rec:
                    records[title] = rec
                continue
            if coord:
                for t in climate_templates(text):
                    pending.setdefault("Template:" + t, []).append((title, coord))
        if i % 20 == 0:
            print(f"batch {i}: {len(records)} records, {len(pending)} templates", file=sys.stderr)
    tmpl = list(pending)
    start = time.time()  # templates are few; give them their own budget so the article cap can't skip them
    for i, batch in enumerate(batches(tmpl)):
        if time.time() - start > TEMPLATE_SECONDS:
            print("time cap hit in templates at batch", i, file=sys.stderr)
            break
        try:
            pages = list(fetch_pages(batch, coords=False))
        except CacheMiss:
            print("cache ends in templates at batch", i, file=sys.stderr)
            break
        for title, text, _ in pages:
            high, low = parse_records(text)
            avg = parse_averages(text)
            for article, coord in pending.get(title, []):
                rec = None if article in avgs else make_avg_record(article, *coord, *avg)
                if rec:
                    avgs[article] = rec
                if article in records:
                    continue
                rec = make_record(article, *coord, high, low)
                if rec:
                    records[article] = rec
        if i % 20 == 0:
            print(f"template batch {i}: {len(records)} records", file=sys.stderr)
    out = sorted(records.values(), key=lambda r: r["name"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "records written to", OUT, file=sys.stderr)
    out = sorted(avgs.values(), key=lambda r: r["name"])
    OUT_AVG.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "average-swing records written to", OUT_AVG, file=sys.stderr)


if __name__ == "__main__":
    main()
