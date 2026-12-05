# Climate Project

Static Leaflet map of temperature swing (record high − record low) per place, data scraped from Wikipedia weather boxes. Owner: Daniel.

## Conventions
- On-page copy stays minimal: Daniel pays per word. Keep the one-line Wikipedia CC BY-SA credit.
- Color direction is Daniel's spec: small swing blue-green, large swing red, continuous.
- `data/climate.json` is committed so the site needs no build or server-side code.

## Data gotchas
- Most articles hold their weather box in a sub-template (`{{Yakutsk weatherbox}}`, `{{Climate of X}}`); the fetcher follows these. Prose like "record high in 2019" is not a weather-box param.
- Wikipedia rate-limits anonymous API use per IP (HTTP 429 + `retry-after`). Raw responses are cached in `cache/` (gitignored), so a rerun resumes where it stopped; `--minutes 0.5` rebuilds from cache alone.
- State/county/"Geography of" pages are dropped (`is_region`): their records mix many stations and inflate the swing.
- Carto basemaps now serve "API key required" tiles; the map uses keyless OSM tiles.
- `index.html` fetches JSON, so view it over HTTP (`python3 -m http.server`), not file://.

## Tests
`python3 -m unittest discover tests`
