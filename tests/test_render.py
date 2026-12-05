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


if __name__ == "__main__":
    unittest.main()
