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
