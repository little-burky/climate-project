# Climate Project

World map of temperature swing: each place's record high minus its record low.
Red = large swing, blue-green = small.

- `index.html`: the map (static; open it via any web server).
- `data/climate.json`: the data, from Wikipedia weather boxes.
- `scripts/fetch_wikipedia.py`: rebuilds the data (`python3 scripts/fetch_wikipedia.py`). Wikipedia throttles it, so one ~30 min run covers about half of the ~31k candidate pages; rerun to add more (responses are cached).

View locally: `python3 -m http.server` then open http://localhost:8000.

Data: Wikipedia contributors, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
