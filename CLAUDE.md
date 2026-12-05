# Climate Project

Static picture (`map.png`) of temperature swing (record high − record low), filled over land by interpolating between places scraped from Wikipedia weather boxes. `index.html` just shows the PNG. Made for Derek; owner: Daniel.

## Conventions
- On-page copy stays minimal: Daniel pays per word. Keep the one-line Wikipedia CC BY-SA credit (page and PNG footer).
- Color direction is Daniel's spec: small swing blue-green, large swing red. Derek's request: hard orange→red step at `BREAK` (86 °C, northern South Dakota's swing) so it groups with Canada/Siberia; below it, blue-green→orange spread over the lower-48 range (`STOPS`, `LO`/`HI`, `BREAK` in `scripts/render_map.py`).
- `data/climate.json` and `map.png` are committed so GitHub Pages needs no build. After changing data or `render_map.py`, re-render and commit `map.png`.

## Re-render
`python scripts/render_map.py` (needs numpy, scipy, matplotlib, cartopy; ~30 s; output is byte-identical for the same input). Look at the PNG before committing. If the PNG size changes, update the `width`/`height` attributes on the `<img>` in `index.html`.
- Zoomable prototype `zoom/index.html` (Leaflet + OSM tiles; Carto basemaps now need a key): `python scripts/render_map.py --overlay` writes `zoom/overlay.png` (4096² Web Mercator, transparent ocean, same colours) and `zoom/places.js` (dots + scale). Re-run and commit them whenever you re-render `map.png`.
- Interpolation: IDW on great-circle distance, 12 nearest places (`idw`). Exact at places, bounded by neighbours.
- Oceans and lakes are drawn over the fill from Natural Earth 50m (cartopy downloads it on first use).
- Land >1,000 km from any place (`FAR_KM`) is filled but lightly hatched.

## Data gotchas
- Most articles hold their weather box in a sub-template (`{{Yakutsk weatherbox}}`, `{{Climate of X}}`); the fetcher follows these. Prose like "record high in 2019" is not a weather-box param.
- Wikipedia rate-limits anonymous API use per IP (HTTP 429 + `retry-after`). Raw responses are cached in `cache/` (gitignored), so a rerun resumes where it stopped; `--minutes 0.5` rebuilds from cache alone.
- State/county/"Geography of" pages are dropped (`is_region`): their records mix many stations and inflate the swing.

## Tests
`python3 -m unittest discover tests` (render tests skip unless numpy/scipy are installed).
