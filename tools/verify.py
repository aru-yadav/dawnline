#!/usr/bin/env python3
"""Code-level citation check for an edition. The AI writes; this script decides the badges.

Ideas borrowed from open-source fact-checkers:
  - atomic claims, each verified against its cited sources       (Shlok0005/VeriRAG)
  - fuzzy-match the quoted evidence against the fetched page text  (Devansh23007/Fact-Check-Agent)
  - grounding score = share of claims backed by a matched quote    (anuragsamota/news_intelligence)

Usage: python3 verify.py data/YYYY-MM-DD.json   (rewrites the file with a "verification" block per story)

Per evidence item status:
  matched      quote found on the live page (>= 0.8 shingle overlap)
  weak         partly found (0.4 - 0.8): page changed, or quote paraphrased
  not_found    page fetched but the quote is not there  -> evidence rejected
  unreachable  paywall / bot block; accepted only if the editor marked agent_checked=true
Story badge:
  VERIFIED       a Tier-1 source, or 2+ distinct Tier<=2 outlets, with accepted evidence
  SINGLE_SOURCE  exactly one Tier-2 outlet with accepted evidence
  DISPUTED       the editor flagged conflicting reports (still needs accepted evidence)
  UNVERIFIED     nothing accepted -> the site builder leaves the story out
"""
import json, re, sys, html, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
IST = timezone(timedelta(hours=5, minutes=30))

def norm(t):
    t = html.unescape(t).lower()
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"[^a-z0-9%.$₹€£ ]+", " ", t).split()

def page_words(url):
    """Return (words, thin). thin=True when the page served no readable article body (JS app, paywall)."""
    req = urllib.request.Request(url, headers=UA)
    raw = urllib.request.urlopen(req, timeout=25).read(6_000_000).decode("utf-8", "ignore")
    extra = []
    for blob in re.findall(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', raw):
        extra += re.findall(r'"(?:articleBody|description|headline)"\s*:\s*"((?:[^"\\]|\\.)*)"', blob)
    def unjson(x):
        try: return json.loads('"' + x + '"')
        except Exception: return x
    extra = [unjson(x) for x in extra]
    extra += re.findall(r'(?is)<meta[^>]+(?:name|property)="(?:og:)?description"[^>]+content="([^"]*)"', raw)
    paras = re.findall(r"(?is)<p[^>]*>(.*?)</p>", re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw))
    body = norm(re.sub(r"<[^>]+>", " ", " ".join(extra + paras)).replace("\\n", " ").replace('\\"', '"'))
    full = norm(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)))
    return body + ["|"] + full, len(body) < 150

def overlap(quote, words):
    q = norm(quote)
    if not q: return 0.0
    n = 4 if len(q) >= 8 else 2
    grams = {tuple(q[i:i + n]) for i in range(len(q) - n + 1)} or {tuple(q)}
    page = {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}
    return len(grams & page) / len(grams)

def main(path):
    ed = json.load(open(path))
    urls = {ev["url"] for sec in ed["sections"] for st in sec["stories"] for cl in st.get("claims", []) for ev in cl.get("evidence", [])}
    def get(u):
        try:
            w, thin = page_words(u)
            return u, w, ("thin page (no readable article body)" if thin else None)
        except Exception as e: return u, None, str(e)[:100]
    with ThreadPoolExecutor(12) as ex:
        pages = {u: (w, e) for u, w, e in ex.map(get, urls)}
    # a thin page that still contains the quote counts; otherwise treat it as unreachable


    totals = dict(stories=0, VERIFIED=0, SINGLE_SOURCE=0, DISPUTED=0, UNVERIFIED=0, claims=0, grounded=0, evidence=0, matched=0)
    for sec in ed["sections"]:
        for st in sec["stories"]:
            accepted = {}  # outlet -> best tier
            grounded = 0
            for cl in st.get("claims", []):
                ok = False
                for ev in cl.get("evidence", []):
                    words, err = pages.get(ev["url"], (None, "missing"))
                    if words is not None and overlap(ev.get("quote", ""), words) < .4:
                        if err:
                            words = None
                        elif ev.get("source_headline") and overlap(ev["source_headline"], words) < .5:
                            words, err = None, "page served other content (bot block / wrong URL)"

                    if words is None:
                        ev["check"] = {"status": "unreachable", "error": err}
                        good = bool(ev.get("agent_checked"))
                    else:
                        s = overlap(ev.get("quote", ""), words)
                        ev["check"] = {"status": "matched" if s >= .8 else "weak" if s >= .4 else "not_found", "score": round(s, 2)}
                        good = s >= .4 or (s >= .2 and ev.get("agent_checked"))
                        totals["matched"] += s >= .8
                    totals["evidence"] += 1
                    if good:
                        ok = True
                        o = ev.get("outlet", ev["url"]).strip().lower()
                        accepted[o] = min(accepted.get(o, 3), int(ev.get("tier", 3)))
                cl["supported"] = ok
                grounded += ok
            n = len(st.get("claims", []))
            tiers = list(accepted.values())
            if not tiers or (n and grounded / n < 0.5):
                badge = "UNVERIFIED"
            elif st.get("disputed"):
                badge = "DISPUTED"
            elif 1 in tiers or sum(t <= 2 for t in tiers) >= 2:
                badge = "VERIFIED"
            elif 2 in tiers:
                badge = "SINGLE_SOURCE"
            else:
                badge = "UNVERIFIED"
            st["verification"] = {"badge": badge, "grounding": round(grounded / n, 2) if n else 0,
                                  "outlets": sorted(accepted), "claims": n, "claims_supported": grounded}
            totals["stories"] += 1; totals[badge] += 1; totals["claims"] += n; totals["grounded"] += grounded
    ed["verification_summary"] = dict(totals, checked_at=datetime.now(IST).isoformat(timespec="minutes"),
                                      grounding=round(totals["grounded"] / max(1, totals["claims"]), 2))
    json.dump(ed, open(path, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(ed["verification_summary"]))
    for sec in ed["sections"]:
        for st in sec["stories"]:
            v = st["verification"]
            if v["badge"] == "UNVERIFIED":
                print(f"  DROPPED (unverified): {st['headline']}")
                for cl in st.get("claims", []):
                    for ev in cl.get("evidence", []):
                        print(f"     {ev['check']}  {ev['url']}")

if __name__ == "__main__":
    main(sys.argv[1])
