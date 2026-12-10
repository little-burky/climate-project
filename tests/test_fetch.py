import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_wikipedia as fw  # noqa: E402


class ParseRecords(unittest.TestCase):
    def test_year_fields_in_celsius(self):
        text = """{{Weather box
| Jul record high C = 38.4
| year record high C = 38.4
| Jan record low C = -63.0
| year record low C = −64.4
}}"""
        self.assertEqual(fw.parse_records(text), (38.4, -64.4))

    def test_fahrenheit_months_only_falls_back_to_max_min(self):
        text = """{{Weather box
| Jan record high F = 50
| Jul record high F = 104
| Jan record low F = -40
| Jul record low F = 41
}}"""
        self.assertEqual(fw.parse_records(text), (40.0, -40.0))

    def test_no_weather_box_params(self):
        text = "Port throughput hit a record high in 2019."
        self.assertEqual(fw.parse_records(text), (None, None))

    def test_only_first_weather_box_is_used(self):
        text = """{{Weather box
| year record high C = 30
| year record low C = 10
}}
{{Weather box
| year record high C = 45
| year record low C = -20
}}"""
        self.assertEqual(fw.parse_records(text), (30.0, 10.0))


class ParseAverages(unittest.TestCase):
    """Average swing: warmest month's mean high minus coldest month's mean low (not the year column)."""
    MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

    def box(self, highs, lows, unit="C"):
        rows = [f"| {m} high {unit} = {h}\n| {m} low {unit} = {lo}" for m, h, lo in zip(self.MON, highs, lows)]
        return "{{Weather box\n| year high C = 99\n| year low C = -99\n" + "\n".join(rows) + "\n}}"

    def test_warmest_high_minus_coldest_low_and_fahrenheit(self):
        highs = [-38.6, -33, -20, -5, 9, 20, 25.5, 21, 9, -8, -27, -36]
        lows = [-45.3, -42, -33, -16, 0, 9, 12, 8, 0, -16, -35, -43]
        self.assertEqual(fw.parse_averages(self.box(highs, lows)), (25.5, -45.3))
        self.assertEqual(fw.parse_averages(self.box([50] * 6 + [104] * 6, [-40] * 6 + [41] * 6, "F")),
                         (40.0, -40.0))
        mixed = self.box(highs, lows).replace(" low C =", " low F =")   # unit chosen per kind, like records
        self.assertEqual(fw.parse_averages(mixed), (25.5, -42.9))

    def test_missing_month_skips_place(self):
        text = self.box([30] * 12, [20] * 12).replace("| Mar low C = 20\n", "")
        self.assertEqual(fw.parse_averages(text), (None, None))


class MakeRecord(unittest.TestCase):
    def test_builds_record_with_swing_and_url(self):
        r = fw.make_record("Yakutsk", 62.03, 129.73, 38.4, -64.4)
        self.assertEqual(r["swing_c"], 102.8)
        self.assertEqual(r["url"], "https://en.wikipedia.org/wiki/Yakutsk")

    def test_rejects_junk(self):
        self.assertIsNone(fw.make_record("A", None, None, 30, 10))   # no coords
        self.assertIsNone(fw.make_record("B", 1, 1, 10, 30))         # swing <= 0
        self.assertIsNone(fw.make_record("C", 1, 1, 100, -40))       # swing > 120
        self.assertIsNone(fw.make_record("D", 1, 1, None, 10))       # missing value
        self.assertIsNone(fw.make_record("New Mexico", 34.5, -106, 50.0, -49.4))  # area, not a place


class IsRegion(unittest.TestCase):
    def test_flags_pages_that_cover_areas_not_places(self):
        for t in ["Geography of Kiribati", "Climate of Texas", "Adamawa State", "Cook County, Illinois",
                  "Sichuan Province", "Bavaria Region"]:
            self.assertTrue(fw.is_region(t), t)

    def test_keeps_towns_and_cities(self):
        for t in ["Yakutsk", "Chicago", "Salt Lake City", "Stateline, Nevada", "Kansas City, Missouri"]:
            self.assertFalse(fw.is_region(t), t)


class ClimateTemplates(unittest.TestCase):
    def test_finds_weatherbox_and_climate_subtemplates(self):
        text = "{{Infobox city}} x {{Yakutsk weatherbox}} {{Climate of Singapore|collapsed=y}} {{Weather box|a=1}}"
        self.assertEqual(fw.climate_templates(text), ["Yakutsk weatherbox", "Climate of Singapore"])


if __name__ == "__main__":
    unittest.main()
