#!/usr/bin/env python3
"""work/unit{N}/annotations.json -> Wikimedia Commons search -> work/unit{N}/candidates.{json,txt}
annotations.json: {"u3_s004": {"year": 1988, "queries": [{"q": "MIT Project Athena", "kind": "place"}]}}
kind: object | place | product | building | person   (person => photo ka saal scene ke saal se match hona chahiye)
skip.json (optional): ["File:Galat photo.jpg", ...]  -> in titles ko dobara nahi dikhayega"""
import html, json, os, re, sys, time
from pathlib import Path
import requests

API = "https://commons.wikimedia.org/w/api.php"
UA = "DocVideoPipeline/1.0 (https://github.com/Sumi-tgupta; personal educational video project)"
MIN_W = int(os.environ.get("MIN_WIDTH", "1000"))
YEAR_TOL = int(os.environ.get("YEAR_TOL", "4"))
PER_QUERY, KEEP_PER_QUERY, KEEP_TOTAL = 25, 4, 8
OK_LIC = re.compile(r"^(public domain|pd(?:[- ]|$)|pdm|cc0|cc[- ]by(?:[- ]sa)?[- ]\d)", re.I)
BAD_LIC = re.compile(r"(?:^|[\s\-_/])(nc|nd)(?:$|[\s\-_/\d])|non-?commercial|no[- ]?deriv|gfdl|fair[- ]use|copyrighted", re.I)
OK_MIME = {"image/jpeg", "image/png", "image/webp"}

S = requests.Session()
S.headers["User-Agent"] = UA


def api(params):
    for i in range(6):
        r = S.get(API, params=params, timeout=60)
        if r.status_code in (429, 503):
            time.sleep(5 * (i + 1)); continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("Commons API rate limit")


def clean(s, n=160):
    s = html.unescape(re.sub(r"<[^>]+>", "", s or ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def meta(ii, key):
    return clean((ii.get("extmetadata", {}).get(key) or {}).get("value", ""), 400)


def search(q):
    d = api(dict(action="query", format="json", formatversion=2, generator="search",
                 gsrsearch=f"filetype:bitmap {q}", gsrnamespace=6, gsrlimit=PER_QUERY,
                 prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1920,
                 iiextmetadatafilter="LicenseShortName|Artist|ImageDescription|DateTimeOriginal"))
    return sorted(d.get("query", {}).get("pages", []), key=lambda p: p.get("index", 999))


def year_of(s):
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", s or "")
    return int(m.group(1)) if m else None


def main(unit):
    W = Path(f"work/unit{unit}")
    ann = json.load(open(W / "annotations.json"))
    skip = set(json.load(open(W / "skip.json"))) if (W / "skip.json").exists() else set()
    scenes = {s["id"]: s for s in json.load(open(W / "transcript.json"))["scenes"]}
    cands, log = {}, []
    for sid, a in ann.items():
        pool, drops = [], {}
        for qi in a.get("queries", []):
            q, kind = qi["q"], qi.get("kind", "object")
            kept = 0
            for p in search(q):
                if kept >= KEEP_PER_QUERY:
                    break
                ii = (p.get("imageinfo") or [{}])[0]
                title = p.get("title", "")
                why = None
                lic = meta(ii, "LicenseShortName")
                yr = year_of(meta(ii, "DateTimeOriginal"))
                if title in skip: why = "skip-list"
                elif ii.get("mime") not in OK_MIME: why = "mime"
                elif ii.get("width", 0) < MIN_W: why = "small"
                elif not OK_LIC.search(lic) or BAD_LIC.search(lic): why = "license"
                elif kind == "person" and (yr is None or a.get("year") is None
                                           or abs(yr - a["year"]) > YEAR_TOL): why = "person-year"
                elif any(c["title"] == title for c in pool): why = "dup"
                if why:
                    drops[why] = drops.get(why, 0) + 1
                    continue
                pool.append(dict(title=title, w=ii["width"], h=ii["height"], license=lic,
                                 artist=meta(ii, "Artist")[:80], year=yr, kind=kind, query=q,
                                 descr=meta(ii, "ImageDescription")[:90],
                                 thumb=ii.get("thumburl") or ii["url"], url=ii["url"],
                                 desc_url=ii.get("descriptionurl", "")))
                kept += 1
            time.sleep(1.0)
        cands[sid] = pool[:KEEP_TOTAL]
        log.append(f"{sid}: {len(cands[sid])} kept, dropped {drops}")
        print(log[-1], flush=True)
    json.dump(cands, open(W / "candidates.json", "w"), ensure_ascii=False, indent=1)
    with open(W / "candidates.txt", "w") as f:
        for sid, pool in cands.items():
            sc = scenes.get(sid, {})
            f.write(f"\n## {sid} (year={ann[sid].get('year')}) {sc.get('text', '')[:110]}\n")
            if not pool:
                f.write("  (kuch nahi mila)\n")
            for i, c in enumerate(pool):
                f.write(f"  [{i}] {c['title']} | {c['w']}x{c['h']} | {c['license']} | {c['year']} | q={c['query']} | {c['descr']}\n")
    (W / "search_log.txt").write_text("\n".join(log) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
