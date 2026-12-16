# The Dawnline — yesterday, verified

**Read it:** https://aru-yadav.github.io/dawnline/

An autonomous morning newspaper. Every day at 6:00 IST an AI editor reads yesterday's news across India, geopolitics, markets, business, AI, tech, quantum, science, ethics and Indian deep-tech/defence. It writes an edition from the sources it read, and **code checks every citation before anything is published**.

```
feeds (≈40 RSS: wires, newsrooms, PIB/RBI/Fed, arXiv, journals)
   │  tools/collect.py   dedupe (URL→title→summary) · cluster across outlets · tier · score
   ▼
candidates/DAY.json
   │  Claude editor (EDITOR.md): selects, researches the articles, writes atomic claims + verbatim quotes
   ▼
data/DAY.json
   │  tools/verify.py    re-fetch every source · fuzzy-match each quote · grounding score
   │                      badges set by code: Verified / Single source / Disputed · unsupported stories dropped
   ▼
   tools/build.py      static site: edition · archive · search · "How we verify"
   ▼
docs/   → published on GitHub Pages
```

## Run it
```bash
python3 tools/collect.py 2026-12-15   # gather candidates
python3 tools/verify.py data/2026-12-15.json
python3 tools/build.py && open docs/index.html
```
Only Python's standard library is used. The daily run is a Claude Code scheduled task whose prompt is "follow EDITOR.md".

## Why trust it
- Every claim carries a verbatim quote and the URL it came from. `verify.py` re-downloads the page and looks for the quote.
- Badges are assigned by code, not by the model. A story with no supported claim never ships.
- Paywalled or bot-blocked pages are labelled `unreachable`, never silently passed.
- See `docs/method.html` for the reader-facing explanation.

## Credits — ideas from open source
- [ai-news-agent / margulis94](https://github.com/martinolszanecki-dot/margulis94): feed-first collection, a "so what" per item
- [xsmvp/ai-daily-news](https://github.com/xsmvp/ai-daily-news): three-step deduplication
- [valuationgeek/daybrief](https://github.com/valuationgeek/daybrief), [pdsdm/FactNews](https://github.com/pdsdm/FactNews): one story clustered across outlets
- [anuragsamota/news_intelligence](https://github.com/anuragsamota/news_intelligence): credibility/recency/corroboration scoring, grounding score
- [Shlok0005/VeriRAG](https://github.com/Shlok0005/VeriRAG): atomic claim checking
- [Devansh23007/Fact-Check-Agent](https://github.com/Devansh23007/Fact-Check-Agent): fuzzy-matching quotes against the source page
