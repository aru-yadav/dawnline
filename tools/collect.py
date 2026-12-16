#!/usr/bin/env python3
"""Collect yesterday's news from curated RSS feeds, dedupe, cluster and score.

Ideas borrowed from open-source digests:
  - feed-first ingestion + "so what" per item  (margulis94 / ai-news-agent)
  - 3-step dedup: URL -> title -> summary      (xsmvp/ai-daily-news)
  - cluster one story across outlets           (valuationgeek/daybrief, pdsdm/FactNews)
  - score = .45 relevance + .25 credibility + .15 recency + .15 corroboration
                                                (anuragsamota/news_intelligence)
Stdlib only. Usage: python3 collect.py [YYYY-MM-DD]   (default: yesterday IST)
Writes ../candidates/YYYY-MM-DD.json
"""
import json, re, sys, html, difflib, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (DailyBrief personal RSS reader)"}

# section -> list of (outlet, url)
FEEDS = json.loads((Path(__file__).parent / "feeds.json").read_text())

TIER1 = ["pib.gov.in", "rbi.org.in", "sebi.gov.in", "mea.gov.in", "federalreserve.gov", "ecb.europa.eu",
         "arxiv.org", "nature.com", "science.org", "un.org", "who.int", "imf.org", "worldbank.org",
         "Press Information Bureau", "Reserve Bank", "Federal Reserve", "arXiv", "Nature"]
TIER2 = ["Reuters", "Associated Press", "AP News", "AFP", "Bloomberg", "Financial Times", "Wall Street Journal",
         "The Economist", "BBC", "Al Jazeera", "Nikkei", "The Hindu", "Indian Express", "Hindustan Times",
         "Mint", "livemint", "Economic Times", "Business Standard", "Moneycontrol", "MIT Technology Review",
         "IEEE Spectrum", "Ars Technica", "The Verge", "TechCrunch", "Quanta", "The Guardian", "CNBC",
         "Defense News", "NDTV", "The Print", "ThePrint", "Scroll", "Deccan Herald", "New York Times",
         "Washington Post", "Politico", "Axios", "Times of India", "Inc42", "Entrackr", "The Quantum Insider",
         "Science", "New Scientist", "Wired", "Nature"]

def tier(outlet, url):
    s = f"{outlet} {url}"
    if any(k.lower() in s.lower() for k in TIER1): return 1
    if any(k.lower() in s.lower() for k in TIER2): return 2
    return 3

def norm_url(u):
    p = urllib.parse.urlsplit(u)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.startswith("utm_")]
    return urllib.parse.urlunsplit((p.scheme, p.netloc.lower().removeprefix("www."), p.path.rstrip("/"), urllib.parse.urlencode(q), ""))

def clean(t):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    return re.sub(r"\s+", " ", t).strip()

def norm_title(t):
    t = re.sub(r"\s+[-|–]\s+[^-|–]{2,40}$", "", t)  # strip " - Outlet" suffix (Google News)
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()

STOP = set("a an the of to in on for and or with at by from as is are was be after over amid says said new its it this that how why what".split())
def words(t):
    return {w for w in norm_title(t).split() if w not in STOP and len(w) > 2}

def parse_date(s):
    if not s: return None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try: d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception: return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def fetch(section, outlet, url):
    try:
        req = urllib.request.Request(url, headers=UA)
        body = urllib.request.urlopen(req, timeout=20).read(8_000_000)
        if b"<!ENTITY" in body[:5000]:  # refuse DTD entity tricks (XXE / billion laughs)
            raise ValueError("feed declares XML entities; skipped")
        root = ET.fromstring(body)
    except Exception as e:
        return section, outlet, url, [], str(e)[:120]
    items = []
    ns = {"a": "http://www.w3.org/2005/Atom", "dc": "http://purl.org/dc/elements/1.1/"}
    for it in root.iter("item"):
        src = it.find("source")
        items.append(dict(title=clean(it.findtext("title")), url=(it.findtext("link") or "").strip(),
                          summary=clean(it.findtext("description"))[:500],
                          published=it.findtext("pubDate") or it.findtext("dc:date", namespaces=ns),
                          outlet=(src.text.strip() if src is not None and src.text else outlet)))
    for it in root.iter("{http://www.w3.org/2005/Atom}entry"):
        link = it.find("a:link", ns)
        items.append(dict(title=clean(it.findtext("a:title", namespaces=ns)),
                          url=link.get("href") if link is not None else "",
                          summary=clean(it.findtext("a:summary", namespaces=ns) or it.findtext("a:content", namespaces=ns))[:500],
                          published=it.findtext("a:published", namespaces=ns) or it.findtext("a:updated", namespaces=ns),
                          outlet=outlet))
    return section, outlet, url, items, None

def main():
    day = sys.argv[1] if len(sys.argv) > 1 else (datetime.now(IST) - timedelta(days=1)).strftime("%Y-%m-%d")
    start = datetime.fromisoformat(day).replace(tzinfo=IST)
    # window: the IST day, plus 6h slack each side for timezone skew in feeds
    lo, hi = start - timedelta(hours=6), start + timedelta(days=1, hours=6)
    jobs = [(sec, o, u.replace("{DATE}", day)) for sec, lst in FEEDS.items() for o, u in lst]
    with ThreadPoolExecutor(16) as ex:
        results = list(ex.map(lambda j: fetch(*j), jobs))

    health, raw = [], []
    for sec, outlet, url, items, err in results:
        kept = 0
        for it in items:
            d = parse_date(it["published"])
            if d is None or not (lo <= d <= hi) or not it["title"]:
                continue
            it.update(section=sec, published=d.astimezone(IST).isoformat(timespec="minutes"),
                      tier=tier(it["outlet"], it["url"]))
            raw.append(it); kept += 1
        health.append(dict(section=sec, outlet=outlet, ok=err is None, items=len(items), in_window=kept, error=err))

    # dedup step 1: URL
    seen, uniq = set(), []
    for it in raw:
        k = norm_url(it["url"])
        if k in seen: continue
        seen.add(k); uniq.append(it)

    # dedup steps 2+3 / clustering: similar title, or similar summary
    clusters = []
    for it in sorted(uniq, key=lambda x: x["tier"]):
        nt = norm_title(it["title"])
        for c in clusters:
            w1, w2 = words(it["title"]), c["_w"]
            jac = len(w1 & w2) / max(1, len(w1 | w2))
            if (difflib.SequenceMatcher(None, nt, c["_nt"]).ratio() > 0.72 or (jac >= 0.45 and len(w1 & w2) >= 3) or
                (it["summary"] and c["summary"] and len(it["summary"]) > 80 and
                 difflib.SequenceMatcher(None, it["summary"][:200], c["summary"][:200]).ratio() > 0.8)):
                c["sources"].append({k: it[k] for k in ("outlet", "url", "tier", "published")})
                c["sections"].add(it["section"])
                break
        else:
            clusters.append(dict(_nt=nt, _w=words(it["title"]), title=it["title"], summary=it["summary"], sections={it["section"]},
                                 sources=[{k: it[k] for k in ("outlet", "url", "tier", "published")}]))

    end = start + timedelta(days=1)
    for c in clusters:
        outlets = {s["outlet"].lower() for s in c["sources"]}
        best = min(s["tier"] for s in c["sources"])
        latest = max(datetime.fromisoformat(s["published"]) for s in c["sources"])
        corroboration = min(len(outlets) / 4, 1.0)
        credibility = {1: 1.0, 2: 0.7, 3: 0.2}[best]
        recency = max(0.0, 1 - abs((end - latest).total_seconds()) / 86400 / 1.5)
        c.update(outlet_count=len(outlets), best_tier=best, sections=sorted(c.pop("sections")),
                 prelim_badge=("VERIFIED" if best == 1 or sum(1 for s in c["sources"] if s["tier"] <= 2) >= 2
                               else "SINGLE_SOURCE" if best == 2 else "UNVERIFIED_TIER3"),
                 # relevance is left to the editor (LLM); this partial score ranks the rest
                 score_partial=round(.25 * credibility + .15 * recency + .15 * corroboration, 3))
        del c["_nt"], c["_w"]
    clusters.sort(key=lambda c: (-c["score_partial"], -c["outlet_count"]))

    out = BASE / "candidates" / f"{day}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(dict(day=day, generated=datetime.now(IST).isoformat(timespec="minutes"),
                                   feed_health=health, clusters=clusters), indent=1, ensure_ascii=False))
    ok = sum(h["ok"] for h in health)
    print(f"{day}: {ok}/{len(health)} feeds ok, {len(raw)} items in window, {len(uniq)} unique, "
          f"{len(clusters)} story clusters, {sum(c['outlet_count'] >= 2 for c in clusters)} multi-outlet -> {out}")
    for h in health:
        if not h["ok"]: print(f"  FEED DOWN: [{h['section']}] {h['outlet']}: {h['error']}")

if __name__ == "__main__":
    main()
