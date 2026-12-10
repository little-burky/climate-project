# Climate Project

World map of temperature swing: each place's record high minus its record low,
filled in over land between the ~10,000 places. Red = large swing, blue-green = small.

- `index.html`: shows `map.png` (static; no scripts).
- `map.png`: the picture, rendered by `scripts/render_map.py`.
- `data/climate.json`: the data, from Wikipedia weather boxes.
- `scripts/fetch_wikipedia.py`: rebuilds the data (`python3 scripts/fetch_wikipedia.py`). Wikipedia throttles it, so one ~30 min run covers about half of the ~31k candidate pages; rerun to add more (responses are cached).
- `scripts/render_map.py`: re-renders `map.png` from the data (~30 s). Needs numpy, scipy, matplotlib, cartopy; the first run downloads Natural Earth coastlines.

Re-render after updating the data:

    python scripts/render_map.py          # writes map.png; --res 0.3 for a quick draft
    python scripts/render_map.py --overlay  # writes zoom/overlay.png + zoom/places.js (~45 s)

`zoom/index.html` is a zoomable prototype: the same fill over OpenStreetMap (Leaflet), with optional dots.

`average/` (picture) and `average/zoom/` repeat both for the average swing: warmest month's average high minus coldest month's average low (`data/climate_avg.json`, places with all 12 months). Rebuild data from cache with `python3 scripts/fetch_wikipedia.py --cache-only`; render with `--metric avg` (plus `--overlay` for the zoom files).

Method: inverse-distance weighting on great-circle distance to the 12 nearest places, so each place keeps its own value and the fill never leaves the range of nearby data. Land more than 1,000 km from any place (parts of Antarctica) is still filled, but lightly hatched.

Tests: `python3 -m unittest discover tests` (render tests skip without numpy/scipy).

Data: Wikipedia contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
