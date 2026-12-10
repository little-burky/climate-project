"""Render map.png: temperature swing (record high - record low) filled over land.

Station values from data/climate.json are spread over a global grid by
inverse-distance weighting (IDW) on great-circle distance to the K nearest
stations: exact at stations, never outside the range of nearby data, and fast.
Oceans are masked with Natural Earth polygons.

Usage: python scripts/render_map.py [--out map.png] [--res 0.15]
       python scripts/render_map.py --overlay   # zoom/overlay.png + zoom/places.js for Leaflet
       add --metric avg for the average swing (data/climate_avg.json -> average/map.png, average/zoom/)
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
EARTH_KM = 6371.0
K, POWER = 12, 2
FAR_KM = 1000           # grid cells farther than this from any station get a light hatch
LO, HI = 20, 105        # swing (°C) range of the colour ramp, clamped
# Derek: hard orange -> red step at northern South Dakota's swing, so it groups with Canada
# and Siberia while the rest of the US spreads over blue-green..orange below it.
BREAK = 86
# Daniel's spec: small swing blue-green -> large swing red. (swing °C, colour); repeated BREAK = hard step.
STOPS = [(LO, "#253f8f"), (35, "#1a7fa8"), (52, "#2fae9a"), (63, "#a6d36a"), (72, "#f5d04c"), (79, "#fba63a"),
         (BREAK, "#ee7a26"), (BREAK, "#c8161e"), (HI, "#5c000b")]
# Average swing (warmest month's mean high - coldest month's mean low): same colours and idea,
# break at northern SD's value (Lemmon 43.2, Mobridge 45.0, Aberdeen 46.1; Sioux Falls 42.7, Rapid City 40.9).
AVG_LO, AVG_HI, AVG_BREAK = 5, 70, 43
AVG_STOPS = [(AVG_LO, "#253f8f"), (12, "#1a7fa8"), (20, "#2fae9a"), (28, "#a6d36a"), (34, "#f5d04c"),
             (39, "#fba63a"), (AVG_BREAK, "#ee7a26"), (AVG_BREAK, "#c8161e"), (AVG_HI, "#5c000b")]
METRICS = {
    "record": dict(data="climate.json", key="swing_c", lo=LO, hi=HI, brk=BREAK, stops=STOPS, step=15,
                   f_ticks=range(40, 181, 20), out=ROOT / "map.png", zoom=ROOT / "zoom", flag="",
                   title="Temperature swing: record high minus record low", label=None,
                   keep=("name", "lat", "lon", "record_high_c", "record_low_c", "swing_c", "url")),
    "avg": dict(data="climate_avg.json", key="avg_swing_c", lo=AVG_LO, hi=AVG_HI, brk=AVG_BREAK,
                stops=AVG_STOPS, step=10, f_ticks=range(20, 121, 20), out=ROOT / "average" / "map.png",
                zoom=ROOT / "average" / "zoom", flag=" --metric avg",
                title="Average swing: warmest month's average high minus coldest month's average low",
                label="Average swing (not record)",
                keep=("name", "lat", "lon", "avg_high_c", "avg_low_c", "avg_swing_c", "url")),
}
OCEAN = "#e6e8eb"
MERC_EDGE = 20037508.342789244  # Web Mercator half-width (m); the square Leaflet maps to lat +-85.0511
OVERLAY_PX = 4096


def colour_scale(metric="record"):
    """(cmap, norm) mapping swing °C to colour: continuous ramp with a hard step at the break."""
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    m = METRICS[metric]
    lo, hi = m["lo"], m["hi"]
    stops = [((s - lo) / (hi - lo), c) for s, c in m["stops"]]
    # One lookup entry per 0.1 °C, so the step lands at the break to within 0.1 °C.
    cmap = LinearSegmentedColormap.from_list("swing", stops, N=10 * (hi - lo))
    return cmap, Normalize(lo, hi, clip=True)


def load(metric):
    """(data, lats, lons, values) for a metric."""
    m = METRICS[metric]
    data = json.loads((ROOT / "data" / m["data"]).read_text())
    return (data, np.array([p["lat"] for p in data]), np.array([p["lon"] for p in data]),
            np.array([p[m["key"]] for p in data]))


def _xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def idw(lats, lons, vals, qlats, qlons, k=K, power=POWER, return_nearest_km=False):
    """Interpolate vals at (qlats, qlons) from the k nearest stations, weight 1/d**power."""
    vals = np.asarray(vals, float)
    k = min(k, len(vals))
    chord, idx = cKDTree(_xyz(lats, lons)).query(_xyz(qlats, qlons), k=k, workers=-1)
    chord, idx = chord.reshape(-1, k), idx.reshape(-1, k)
    ang = 2 * np.arcsin(np.clip(chord / 2, 0, 1))          # great-circle angle, radians
    w = 1.0 / np.maximum(ang, 1e-12) ** power
    out = (w * vals[idx]).sum(1) / w.sum(1)
    hit = ang[:, 0] < 1e-9
    out[hit] = vals[idx[hit, 0]]
    return (out, ang[:, 0] * EARTH_KM) if return_nearest_km else out


def mercator_row_lats(n):
    """Latitude at the centre of each of n image rows spanning Web Mercator, north first."""
    y = np.pi * (1 - (2 * np.arange(n) + 1) / n)
    return np.degrees(np.arctan(np.sinh(y)))


def overlay_pixels(grid, near_km, land, metric="record"):
    """RGBA uint8 image: map.png colours on land (land may be a 0..1 coverage), clear ocean,
    sparse diagonal hatch where the nearest place is > FAR_KM away."""
    cmap, norm = colour_scale(metric)
    px = cmap(norm(grid))
    rows, cols = np.indices(grid.shape)
    hatch = (near_km > FAR_KM) & ((rows + cols) % 12 == 0)
    px[hatch, :3] *= 0.55
    px[..., 3] = np.asarray(land, float)
    return np.round(px * 255).astype(np.uint8)


def land_coverage(n):
    """n x n land fraction (0..1) in Web Mercator from Natural Earth 50m oceans + lakes."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature

    merc = ccrs.Mercator.GOOGLE
    fig = plt.figure(figsize=(n / 100, n / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1], projection=merc)
    ax.set_extent((-MERC_EDGE, MERC_EDGE, -MERC_EDGE, MERC_EDGE), crs=merc)
    ax.set_facecolor("black")
    ax.spines["geo"].set_visible(False)
    for f in (cfeature.OCEAN, cfeature.LAKES):
        ax.add_feature(f.with_scale("50m"), facecolor="white", edgecolor="none")
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[..., 0]
    plt.close(fig)
    assert img.shape == (n, n), img.shape
    return 1 - img / 255.0


def render_overlay(outdir, n=OVERLAY_PX, metric="record"):
    """zoom/overlay.png (Web Mercator, transparent ocean) and zoom/places.js (dots + scale)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    m = METRICS[metric]
    data, lats, lons, vals = load(metric)

    qlon = -180 + 360 * (np.arange(n) + 0.5) / n
    grid, near = np.empty((n, n)), np.empty((n, n))
    for i, lat in enumerate(mercator_row_lats(n)):    # row by row: n*n*K at once does not fit in RAM
        grid[i], near[i] = idw(lats, lons, vals, np.full(n, lat), qlon, return_nearest_km=True)
    px = overlay_pixels(grid, near, land_coverage(n), metric)
    outdir.mkdir(parents=True, exist_ok=True)
    plt.imsave(outdir / "overlay.png", px, metadata={"Software": None})
    places = [{k: p[k] for k in m["keep"]} for p in data]
    scale = {"lo": m["lo"], "hi": m["hi"], "break": m["brk"], "stops": m["stops"], "far_km": FAR_KM}
    (outdir / "places.js").write_text(
        f"// Generated by scripts/render_map.py --overlay{m['flag']}. Data: Wikipedia weather boxes, CC BY-SA 4.0.\n"
        f"window.SWING_SCALE = {json.dumps(scale)};\n"
        f"window.PLACES = {json.dumps(places, ensure_ascii=False, separators=(',', ':'))};\n",
        encoding="utf-8")


def render(out, res, metric="record"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature

    m = METRICS[metric]
    lo, hi, brk = m["lo"], m["hi"], m["brk"]
    data, lats, lons, vals = load(metric)

    glon = np.arange(-180 + res / 2, 180, res)
    glat = np.arange(-90 + res / 2, 90, res)
    LON, LAT = np.meshgrid(glon, glat)
    grid, near = idw(lats, lons, vals, LAT.ravel(), LON.ravel(), return_nearest_km=True)
    grid, near = grid.reshape(LAT.shape), near.reshape(LAT.shape)

    cmap, norm = colour_scale(metric)
    pc = ccrs.PlateCarree()

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "hatch.linewidth": 0.35,
                         "hatch.color": "#5c6166"})
    fig = plt.figure(figsize=(12, 7.4), dpi=200, facecolor="white")
    ax = fig.add_axes([0.005, 0.2, 0.99, 0.72], projection=ccrs.Robinson())
    ax.set_global()
    ax.imshow(grid, origin="lower", extent=(-180, 180, -90, 90), transform=pc, cmap=cmap, norm=norm,
              interpolation="bilinear", regrid_shape=2400, zorder=1)
    ax.contourf(glon, glat, near, levels=[FAR_KM, 1e9], colors="none", hatches=["////"],
                transform=pc, zorder=2)
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), facecolor=OCEAN, edgecolor="none", zorder=3)
    ax.add_feature(cfeature.LAKES.with_scale("50m"), facecolor=OCEAN, edgecolor="none", zorder=3)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="white", linewidth=0.3, alpha=0.7, zorder=4)
    ax.coastlines("50m", linewidth=0.35, color="#555b61", zorder=5)
    ax.spines["geo"].set_edgecolor("#b8bec4")

    fig.text(0.5, 0.955, m["title"], ha="center", fontsize=17, weight="bold", color="#1f2328")

    cax = fig.add_axes([0.3, 0.095, 0.4, 0.022])
    cb = fig.colorbar(plt.cm.ScalarMappable(norm, cmap), cax=cax, orientation="horizontal", extend="both")
    cb.set_ticks([*range(lo, brk - 5, m["step"]), brk, hi])
    cb.outline.set_visible(False)
    cax.axvline(brk, color="#1f2328", linewidth=1.2)
    cax.tick_params(labelsize=10, colors="#1f2328")
    for t, lab in zip(cb.get_ticks(), cax.get_xticklabels()):
        if t == brk:
            lab.set_fontweight("bold")
    if m["label"]:
        cax.text(1.06, 0.5, m["label"], transform=cax.transAxes, ha="left", va="center", fontsize=11,
                 weight="bold", color="#1f2328")
    fah = cax.secondary_xaxis("top", functions=(lambda c: c * 9 / 5, lambda f: f * 5 / 9))
    fah.set_ticks(m["f_ticks"])
    fah.tick_params(labelsize=10, colors="#57606a")
    cax.text(-0.06, -1.1, "°C", transform=cax.transAxes, ha="right", va="center", fontsize=11)
    cax.text(-0.06, 2.1, "°F", transform=cax.transAxes, ha="right", va="center", fontsize=11, color="#57606a")

    fig.text(0.5, 0.022,
             f"Filled between {len(data):,} places (hatched: >{FAR_KM:,} km from any).  "
             "Data: Wikipedia weather boxes, CC BY-SA 4.0.",
             ha="center", fontsize=9, color="#57606a")

    fig.savefig(out, dpi=200, metadata={"Software": None})
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--metric", choices=METRICS, default="record",
                    help="record: record high - record low (map.png, zoom/); "
                         "avg: warmest-month mean high - coldest-month mean low (average/)")
    ap.add_argument("--out", help="default: map.png, or average/map.png for --metric avg")
    ap.add_argument("--res", type=float, default=0.15, help="grid step in degrees")
    ap.add_argument("--overlay", action="store_true", help="write zoom/overlay.png + zoom/places.js instead (ignores --out/--res)")
    a = ap.parse_args()
    m = METRICS[a.metric]
    t = time.time()
    if a.overlay:
        a.out = m["zoom"]
        render_overlay(a.out, metric=a.metric)
    else:
        a.out = a.out or m["out"]
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        render(a.out, a.res, a.metric)
    print(f"wrote {a.out} in {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
