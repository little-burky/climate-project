"""Render map.png: temperature swing (record high - record low) filled over land.

Station values from data/climate.json are spread over a global grid by
inverse-distance weighting (IDW) on great-circle distance to the K nearest
stations: exact at stations, never outside the range of nearby data, and fast.
Oceans are masked with Natural Earth polygons.

Usage: python scripts/render_map.py [--out map.png] [--res 0.15]
       python scripts/render_map.py --overlay   # zoom/overlay.png + zoom/places.js for Leaflet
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
OCEAN = "#e6e8eb"
MERC_EDGE = 20037508.342789244  # Web Mercator half-width (m); the square Leaflet maps to lat +-85.0511
OVERLAY_PX = 4096


def colour_scale():
    """(cmap, norm) mapping swing °C to colour: continuous ramp with a hard step at BREAK."""
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    stops = [((s - LO) / (HI - LO), c) for s, c in STOPS]
    # One lookup entry per 0.1 °C, so the step lands at BREAK to within 0.1 °C.
    cmap = LinearSegmentedColormap.from_list("swing", stops, N=10 * (HI - LO))
    return cmap, Normalize(LO, HI, clip=True)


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


def overlay_pixels(grid, near_km, land):
    """RGBA uint8 image: map.png colours on land (land may be a 0..1 coverage), clear ocean,
    sparse diagonal hatch where the nearest place is > FAR_KM away."""
    cmap, norm = colour_scale()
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


def render_overlay(outdir, n=OVERLAY_PX):
    """zoom/overlay.png (Web Mercator, transparent ocean) and zoom/places.js (dots + scale)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    data = json.loads((ROOT / "data" / "climate.json").read_text())
    lats = np.array([p["lat"] for p in data])
    lons = np.array([p["lon"] for p in data])
    vals = np.array([p["swing_c"] for p in data])

    qlon = -180 + 360 * (np.arange(n) + 0.5) / n
    grid, near = np.empty((n, n)), np.empty((n, n))
    for i, lat in enumerate(mercator_row_lats(n)):    # row by row: n*n*K at once does not fit in RAM
        grid[i], near[i] = idw(lats, lons, vals, np.full(n, lat), qlon, return_nearest_km=True)
    px = overlay_pixels(grid, near, land_coverage(n))
    outdir.mkdir(exist_ok=True)
    plt.imsave(outdir / "overlay.png", px, metadata={"Software": None})
    keep = ("name", "lat", "lon", "record_high_c", "record_low_c", "swing_c", "url")
    places = [{k: p[k] for k in keep} for p in data]
    scale = {"lo": LO, "hi": HI, "break": BREAK, "stops": STOPS, "far_km": FAR_KM}
    (outdir / "places.js").write_text(
        "// Generated by scripts/render_map.py --overlay. Data: Wikipedia weather boxes, CC BY-SA 4.0.\n"
        f"window.SWING_SCALE = {json.dumps(scale)};\n"
        f"window.PLACES = {json.dumps(places, ensure_ascii=False, separators=(',', ':'))};\n",
        encoding="utf-8")


def render(out, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature

    data = json.loads((ROOT / "data" / "climate.json").read_text())
    lats = np.array([p["lat"] for p in data])
    lons = np.array([p["lon"] for p in data])
    vals = np.array([p["swing_c"] for p in data])

    glon = np.arange(-180 + res / 2, 180, res)
    glat = np.arange(-90 + res / 2, 90, res)
    LON, LAT = np.meshgrid(glon, glat)
    grid, near = idw(lats, lons, vals, LAT.ravel(), LON.ravel(), return_nearest_km=True)
    grid, near = grid.reshape(LAT.shape), near.reshape(LAT.shape)

    cmap, norm = colour_scale()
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

    fig.text(0.5, 0.955, "Temperature swing: record high minus record low", ha="center",
             fontsize=17, weight="bold", color="#1f2328")

    cax = fig.add_axes([0.3, 0.095, 0.4, 0.022])
    cb = fig.colorbar(plt.cm.ScalarMappable(norm, cmap), cax=cax, orientation="horizontal", extend="both")
    cb.set_ticks([*range(LO, BREAK - 5, 15), BREAK, HI])
    cb.outline.set_visible(False)
    cax.axvline(BREAK, color="#1f2328", linewidth=1.2)
    cax.tick_params(labelsize=10, colors="#1f2328")
    for t, lab in zip(cb.get_ticks(), cax.get_xticklabels()):
        if t == BREAK:
            lab.set_fontweight("bold")
    fah = cax.secondary_xaxis("top", functions=(lambda c: c * 9 / 5, lambda f: f * 5 / 9))
    fah.set_ticks(range(40, 181, 20))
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
    ap.add_argument("--out", default=str(ROOT / "map.png"))
    ap.add_argument("--res", type=float, default=0.15, help="grid step in degrees")
    ap.add_argument("--overlay", action="store_true", help="write zoom/overlay.png + zoom/places.js instead (ignores --out/--res)")
    a = ap.parse_args()
    t = time.time()
    if a.overlay:
        a.out = ROOT / "zoom"
        render_overlay(a.out)
    else:
        render(a.out, a.res)
    print(f"wrote {a.out} in {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
