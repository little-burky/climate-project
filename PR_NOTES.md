## Summary

Static world map of temperature swing (record high − record low) from Wikipedia weather boxes.

```text
scripts/fetch_wikipedia.py          # stdlib; cached, throttle-aware MediaWiki client
  embeddedin Template:Weather box   # ~31k candidate articles
  articles, 50/batch                # wikitext + prop=coordinates
    parse_records (year row, else month max/min; F→C)
    else follow {{X weatherbox}} / {{Climate of X}} sub-templates
  make_record                       # drops no coords, swing ≤0 or >120 °C, regions
data/climate.json                   # 10,125 places, committed
index.html                          # Leaflet + OSM tiles, teal→red scale, °C/°F, popup link
```

## Evidence

- **Tests:** `python3 -m unittest discover tests`: 9 pass (parser, F→C, month fallback, junk/region filter, sub-template detection).
- **Spot-checks vs Wikipedia:** Yakutsk 38.4 / −64.4 → 102.8 °C; Honolulu 35.0 / 11.2 → 23.8 °C; Chicago 42.8 / −31.7 → 74.5 °C. All match their weather boxes.
- **429 fix:** before, the run stalled on `HTTP 429` after ~20 requests. After (1 s spacing + honoring `Retry-After`), the full 30-min run completed.

## Merge Danger

**Door:** two-way

**Blast Radius:** none (new static site, no consumers)

Known gaps: ~300 of 616 batches fetched within the 30-min cap (rerun to extend); Singapore absent (no reachable weather box); a few country pages (e.g. Kiribati) remain.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
