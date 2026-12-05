import sys
import unittest
from pathlib import Path

try:
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import render_map as render
except ImportError:  # numpy/scipy missing: still let the fetch tests run
    render = None


@unittest.skipIf(render is None, "render_map needs numpy and scipy")
class Idw(unittest.TestCase):
    def setUp(self):
        self.lats = np.array([0.0, 0.0, 60.0])
        self.lons = np.array([0.0, 20.0, 100.0])
        self.vals = np.array([30.0, 70.0, 90.0])

    def test_returns_station_value_at_station(self):
        out = render.idw(self.lats, self.lons, self.vals, np.array([0.0, 60.0]), np.array([20.0, 100.0]))
        np.testing.assert_allclose(out, [70.0, 90.0], atol=1e-6)

    def test_between_two_stations_value_lies_between(self):
        out = render.idw(self.lats[:2], self.lons[:2], self.vals[:2], np.array([0.0, 0.0]), np.array([5.0, 10.0]))
        self.assertTrue(np.all((out > 30) & (out < 70)), out)
        self.assertLess(out[0], out[1])           # nearer the 30 station -> lower
        self.assertAlmostEqual(out[1], 50.0, 6)   # midpoint of equal weights

    def test_wraps_across_dateline(self):
        out = render.idw(np.array([0.0, 0.0]), np.array([179.0, 0.0]), np.array([10.0, 90.0]),
                         np.array([0.0]), np.array([-179.5]))
        self.assertLess(out[0], 20.0)             # -179.5 is next to 179, far from 0


@unittest.skipIf(render is None, "render_map needs numpy and scipy")
class ColourScale(unittest.TestCase):
    """Derek: hard orange->red jump at northern South Dakota's swing (~86 °C)."""

    def rgb(self, swing):
        cmap, norm = render.colour_scale()
        return np.array(cmap(norm(swing))[:3])

    def is_red(self, c):
        return c[0] > 0.5 and c[1] < 0.25 and c[2] < 0.25

    def test_hard_step_orange_to_red_at_break(self):
        below, above = self.rgb(85.95), self.rgb(86.05)
        self.assertFalse(self.is_red(below), below)
        self.assertGreater(below[1], 0.45, below)       # orange keeps plenty of green
        self.assertTrue(self.is_red(above), above)
        self.assertGreater(below[1] - above[1], 0.25)   # a jump, not a blend

    def test_aberdeen_red_sioux_falls_not(self):
        self.assertTrue(self.is_red(self.rgb(89.4)))    # Aberdeen SD
        self.assertFalse(self.is_red(self.rgb(84.4)))   # Sioux Falls SD

    def test_us_range_below_break_gets_distinct_colours(self):
        cols = [self.rgb(s) for s in (45, 60, 70, 78, 84)]
        for a, b in zip(cols, cols[1:]):
            self.assertGreater(np.abs(a - b).sum(), 0.15, (a, b))
        self.assertFalse(any(self.is_red(c) for c in cols))

    def test_small_swing_blue_green_bigger_red_darker(self):
        lo = self.rgb(35)
        self.assertGreater(lo[2], lo[0])                 # blue-green end
        self.assertLess(self.rgb(105).sum(), self.rgb(87).sum())


@unittest.skipIf(render is None, "render_map needs numpy and scipy")
class MercatorRows(unittest.TestCase):
    """Overlay rows must sit where Leaflet's Web Mercator puts them (bounds +-85.0511)."""

    def test_rows_span_web_mercator_top_to_bottom(self):
        lat = render.mercator_row_lats(4)
        self.assertTrue(np.all(np.diff(lat) < 0))                   # north first, like an image
        np.testing.assert_allclose(lat, -lat[::-1], atol=1e-9)      # symmetric about the equator
        # 4 rows over y in [-pi, pi]: centres at y = 3pi/4, pi/4 -> lat = 2*atan(e^y) - 90
        np.testing.assert_allclose(lat[:2], [79.17133, 40.97990], atol=1e-4)


@unittest.skipIf(render is None, "render_map needs numpy and scipy")
class OverlayPixels(unittest.TestCase):
    def test_ocean_clear_land_coloured_like_map_png(self):
        grid = np.array([[30.0, 90.0], [60.0, 60.0]])
        land = np.array([[True, True], [False, True]])
        near = np.zeros_like(grid)
        px = render.overlay_pixels(grid, near, land)
        self.assertEqual(px.shape, (2, 2, 4))
        self.assertEqual(px.dtype, np.uint8)
        self.assertEqual(px[1, 0, 3], 0)                            # ocean transparent
        cmap, norm = render.colour_scale()
        for (r, c), v in {(0, 0): 30.0, (0, 1): 90.0, (1, 1): 60.0}.items():
            want = np.round(np.array(cmap(norm(v))) * 255)
            np.testing.assert_allclose(px[r, c], want, atol=1)       # same colour, opaque


if __name__ == "__main__":
    unittest.main()
