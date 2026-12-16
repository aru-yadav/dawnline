#!/usr/bin/env python3
"""Render the static site from data/*.json (verified editions).

  docs/index.html          latest edition
  docs/e/YYYY-MM-DD.html   every edition
  docs/archive.html        all editions
  docs/method.html         how sourcing and verification work
  docs/search.html + search.json
Stories the verifier marked UNVERIFIED are never rendered.
"""
import json, html, shutil
from pathlib import Path
from datetime import date

BASE = Path(__file__).resolve().parent.parent
DATA, SITE = BASE / "data", BASE / "docs"   # docs/ is what GitHub Pages serves
NAME, TAGLINE = "The Dawnline", "Yesterday, verified. Every morning at six."
BADGE = {"VERIFIED": ("Verified", "v"), "SINGLE_SOURCE": ("Single source", "s"), "DISPUTED": ("Disputed / developing", "d")}
TIER = {1: "Primary", 2: "Established newsroom", 3: "Other"}

def e(x): return html.escape(str(x if x is not None else ""), quote=True)
def safe_url(u): return u if isinstance(u, str) and u.startswith(("https://", "http://")) else "#"
def nice(d): return date.fromisoformat(d).strftime("%A, %-d %B %Y")
def host(u):
    try: return u.split("/")[2].removeprefix("www.")
    except Exception: return ""

def page(title, body, root="", desc=TAGLINE):
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>
<meta name="description" content="{e(desc)}"><link rel="stylesheet" href="{root}assets/style.css">
<script>document.documentElement.dataset.theme=localStorage.theme||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')</script>
</head><body>
<header class="top"><a class="brand" href="{root}index.html">{NAME}</a>
<nav><a href="{root}index.html">Today</a><a href="{root}archive.html">Archive</a><a href="{root}search.html">Search</a><a href="{root}method.html">How we verify</a>
<button id="theme" aria-label="Toggle dark mode">◐</button></nav></header>
{body}
<footer><p><b>{NAME}</b> — {TAGLINE}</p><p>Every story links to its sources. Badges are assigned by an automated citation check, not by the writer. <a href="{root}method.html">Method</a>.</p>
<p class="fine">Not investment advice. Summaries are machine-assisted; read the sources for full context.</p></footer>
<script src="{root}assets/app.js"></script></body></html>"""

def story_html(st, lead=False):
    v = st["verification"]; label, cls = BADGE[v["badge"]]
    srcs = {}
    for cl in st.get("claims", []):
        for ev in cl.get("evidence", []):
            srcs.setdefault(ev["url"], ev)
    for s in st.get("sources", []):
        srcs.setdefault(s["url"], s)
    links = " · ".join(f'<a href="{e(safe_url(u))}" target="_blank" rel="noopener" title="{e(TIER.get(int(s.get("tier",3)),""))}">{e(s.get("outlet") or host(u))}</a>' for u, s in srcs.items())
    dev = f'<span class="dev">Developing — follows {e(st["developing_from"])}</span>' if st.get("developing_from") else ""
    lens = f'<div class="lens"><b>Founder’s lens</b> {e(st["founder_angle"])}</div>' if st.get("founder_angle") else ""
    claims = "".join(
        f'<li class="{"ok" if c.get("supported") else "no"}">{e(c["text"])}' +
        "".join(f'<span class="ev">“{e(ev.get("quote",""))}” — <a href="{e(safe_url(ev["url"]))}" target="_blank" rel="noopener">{e(ev.get("outlet") or host(ev["url"]))}</a> <i class="ck {e(ev.get("check",{}).get("status",""))}">{e(ev.get("check",{}).get("status","").replace("_"," "))}</i></span>' for ev in c.get("evidence", []))
        + "</li>" for c in st.get("claims", []))
    return f"""<article class="story{' lead' if lead else ''}" id="{e(st['id'])}" data-badge="{cls}">
<div class="meta"><span class="badge {cls}">{label}</span>{dev}<span class="g" title="Share of claims backed by a quote found in a cited source">{int(v['grounding']*100)}% grounded · {len(v['outlets'])} outlet{'s' if len(v['outlets'])!=1 else ''}</span></div>
<h3>{e(st['headline'])}</h3><p class="sum">{e(st['summary'])}</p>
<p class="why"><b>Why it matters</b> {e(st.get('why_it_matters',''))}</p>{lens}
<details><summary>Evidence ({v['claims_supported']}/{v['claims']} claims checked)</summary><ul class="claims">{claims}</ul></details>
<p class="src">{links}</p></article>"""

def edition_html(ed, root):
    vs = ed.get("verification_summary", {})
    secs = [s for s in ed["sections"] if any(st["verification"]["badge"] != "UNVERIFIED" for st in s["stories"])]
    nav = "".join(f'<a href="#{e(s["id"])}">{e(s["title"])}</a>' for s in secs)
    nav += '<a href="#watch">Watch</a><a href="#roundup">In brief</a><a href="#sources">Sources</a>'
    ticker = "".join(
        f'<a class="tk" href="{e(safe_url(m.get("source_url")))}" target="_blank" rel="noopener"><span>{e(m["name"])}</span><b>{e(m.get("close","n/a"))}</b>'
        f'<i class="{"up" if str(m.get("change_pct","")).startswith("+") else "dn" if str(m.get("change_pct","")).startswith("-") else ""}">{e(m.get("change_pct",""))}</i></a>'
        for m in ed.get("markets", []))
    body = []
    for s in secs:
        sts = [st for st in s["stories"] if st["verification"]["badge"] != "UNVERIFIED"]
        front = s["id"] == "front"
        body.append(f'<section id="{e(s["id"])}" class="sec{" front" if front else ""}"><h2>{e(s["title"])}</h2><div class="grid">'
                    + "".join(story_html(st, lead=front and i == 0) for i, st in enumerate(sts)) + "</div></section>")
    watch = "".join(f'<li><time>{e(w.get("date",""))}</time><div><b>{e(w["event"])}</b><p>{e(w.get("why",""))}</p></div></li>' for w in ed.get("watch", []))
    roundup = "".join(f'<li>{e(r["text"])} <a href="{e(safe_url(r.get("url")))}" target="_blank" rel="noopener">{e(r.get("outlet") or host(r.get("url","")))}</a></li>' for r in ed.get("roundup", []))
    allsrc = {}
    for s in secs:
        for st in s["stories"]:
            if st["verification"]["badge"] == "UNVERIFIED": continue
            for cl in st.get("claims", []):
                for ev in cl.get("evidence", []):
                    allsrc.setdefault(s["title"], {}).setdefault(ev["url"], ev)
    appendix = "".join(f'<h4>{e(t)}</h4><ul>' + "".join(
        f'<li><a href="{e(safe_url(u))}" target="_blank" rel="noopener">{e(ev.get("outlet") or host(u))}</a> <span class="t">{e(TIER.get(int(ev.get("tier",3))))}</span> <i class="ck {e(ev.get("check",{}).get("status",""))}">{e(ev.get("check",{}).get("status","").replace("_"," "))}</i> <span class="u">{e(host(u))}</span></li>'
        for u, ev in d.items()) + "</ul>" for t, d in allsrc.items())
    return f"""<div class="mast"><p class="dl">News of {e(nice(ed['day']))} · Published {e(ed.get('published','06:00 IST'))}</p>
<h1>{NAME}</h1><p class="tag">{TAGLINE}</p></div>
<div class="ticker">{ticker}</div>
<nav class="secnav">{nav}</nav>
<aside class="note"><div><b>Editor’s note</b> {e(ed.get('editor_note',''))}</div>
<dl><div><dt>Stories</dt><dd>{vs.get('stories',0)-vs.get('UNVERIFIED',0)}</dd></div><div><dt>Verified</dt><dd class="v">{vs.get('VERIFIED',0)}</dd></div>
<div><dt>Single source</dt><dd class="s">{vs.get('SINGLE_SOURCE',0)}</dd></div><div><dt>Disputed</dt><dd class="d">{vs.get('DISPUTED',0)}</dd></div>
<div><dt>Dropped</dt><dd>{vs.get('UNVERIFIED',0)}</dd></div><div><dt>Grounding</dt><dd>{int(vs.get('grounding',0)*100)}%</dd></div></dl>
<div class="filters">Show: <button data-f="all" class="on">All</button><button data-f="v">Verified only</button></div></aside>
<main>{''.join(body)}
<section id="watch" class="sec"><h2>Decisions &amp; dates to watch</h2><ol class="watch">{watch}</ol><p class="fine">A calendar of what could move, not advice on what to do.</p></section>
<section id="roundup" class="sec"><h2>In brief</h2><ul class="roundup">{roundup}</ul></section>
<section id="sources" class="sec"><h2>Sources &amp; verification</h2><p class="fine">Every source cited above, with its tier and the result of the automated quote check.</p><div class="appx">{appendix}</div></section></main>"""

METHOD = """<main class="prose"><h1>How we verify</h1>
<p>{name} is written every morning by an AI research agent and checked by code before anything is published.</p>
<h2>1 · Collect</h2><p>About forty curated feeds — wire and newsroom RSS, regulators and central banks (PIB, RBI, the Fed), arXiv and journals — are pulled for the previous day (India Standard Time). Duplicates are removed by URL, title and summary, and reports of the same event from different outlets are grouped so we can see how many independent newsrooms covered it.</p>
<h2>2 · Research and write</h2><p>The agent reads the actual articles, records every fact it uses together with a short verbatim quote from the source, and writes only from that record. Each story is broken into separate claims.</p>
<h2>3 · Check in code</h2><p>A verifier re-downloads every cited page and looks for each quote. A claim counts only if its quote is found. The badge comes from this check, not from the writer:</p>
<ul><li><span class="badge v">Verified</span> a primary source (government, regulator, filing, paper) or two or more independent established newsrooms.</li>
<li><span class="badge s">Single source</span> one established newsroom so far.</li>
<li><span class="badge d">Disputed / developing</span> reports conflict, or the facts are still moving.</li>
<li>Anything else is dropped and does not appear.</li></ul>
<p>Pages behind a paywall cannot be re-downloaded. They count only if the agent read them during research, and they show as <i class="ck unreachable">unreachable</i> so you can see it.</p>
<h2>Source tiers</h2><p><b>Primary</b>: governments, regulators, courts, company filings, peer-reviewed papers. <b>Established newsrooms</b>: Reuters, AP, Bloomberg, FT, BBC, The Hindu, Indian Express, Mint, Business Standard, Nature and the like. <b>Other</b>: never enough on its own.</p>
<h2>Limits</h2><p>Automated checks confirm that a quote exists in a source, not that the source is right. Two outlets repeating the same wire story are not truly independent. Read the linked sources before you act on anything, and treat the markets and dates sections as information, not advice.</p>
<h2>Built on ideas from open source</h2><p>Feed-first collection and a “so what” per story (ai-news-agent / margulis94); three-step deduplication (xsmvp/ai-daily-news); grouping one story across outlets (daybrief, FactNews); source scoring by credibility, recency and corroboration (news_intelligence); claim-by-claim checking (VeriRAG); and fuzzy-matching quotes against the source page (Fact-Check-Agent).</p></main>"""

SEARCH = """<main class="prose"><h1>Search the archive</h1><input id="q" type="search" placeholder="RBI, quantum, iDEX, Ukraine…" autofocus>
<p class="fine" id="n"></p><ol id="res" class="results"></ol></main>"""

def main():
    eds = sorted((json.load(open(p)) for p in DATA.glob("*.json")), key=lambda d: d["day"], reverse=True)
    eds = [d for d in eds if "verification_summary" in d]
    (SITE / "e").mkdir(parents=True, exist_ok=True)
    shutil.copytree(Path(__file__).parent / "assets", SITE / "assets", dirs_exist_ok=True)
    index = []
    for ed in eds:
        (SITE / "e" / f"{ed['day']}.html").write_text(page(f"{NAME} — {nice(ed['day'])}", edition_html(ed, "../"), "../", ed.get("editor_note", TAGLINE)))
        for s in ed["sections"]:
            for st in s["stories"]:
                if st["verification"]["badge"] != "UNVERIFIED":
                    index.append(dict(d=ed["day"], s=s["title"], h=st["headline"], t=st["summary"], id=st["id"], b=BADGE[st["verification"]["badge"]][1]))
    if not eds:
        (SITE / "index.html").write_text(page(NAME, f'<div class="mast"><p class="dl">Coming soon</p><h1>{NAME}</h1><p class="tag">{TAGLINE}</p></div>'
            '<main class="prose"><p>The first edition publishes at 06:00 IST. Each morning an AI editor reads yesterday’s news across India, geopolitics, markets, AI, tech, quantum, science, ethics and deep-tech &amp; defence, and code checks every citation before anything goes out.</p>'
            '<p><a href="method.html">How we verify →</a></p></main>'))
    if eds:
        (SITE / "index.html").write_text(page(f"{NAME} — {nice(eds[0]['day'])}", edition_html(eds[0], ""), "", eds[0].get("editor_note", TAGLINE)))
    rows = "".join(f'<li><a href="e/{d["day"]}.html"><time>{e(nice(d["day"]))}</time><span>{e(next((st["headline"] for s in d["sections"] for st in s["stories"] if st["verification"]["badge"]!="UNVERIFIED"), ""))}</span></a>'
                   f'<em>{d["verification_summary"]["VERIFIED"]} verified · {int(d["verification_summary"]["grounding"]*100)}% grounded</em></li>' for d in eds)
    (SITE / "archive.html").write_text(page(f"Archive — {NAME}", f'<main class="prose"><h1>Archive</h1><ol class="archive">{rows}</ol></main>'))
    (SITE / "method.html").write_text(page(f"How we verify — {NAME}", METHOD.format(name=NAME)))
    (SITE / "search.html").write_text(page(f"Search — {NAME}", SEARCH))
    (SITE / ".nojekyll").write_text("")
    (SITE / "search.json").write_text(json.dumps(index, ensure_ascii=False))
    print(f"built {len(eds)} edition(s), {len(index)} stories -> {SITE}")

if __name__ == "__main__":
    main()
