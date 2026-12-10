import unittest

from elevation_profile import build_elevation_profile


class ElevationProfileTests(unittest.TestCase):

    def test_valid_profile(self):
        p = build_elevation_profile([
            [44, 36, 400],
            [44.001, 36.001, 450]
        ])
        self.assertIsNotNone(p)
        self.assertEqual(p["source"], "BRouter")
        self.assertEqual(p["samples"][0]["distance_m"], 0)
        self.assertGreater(p["samples"][1]["distance_m"], 0)

    def test_missing_elevation(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36],
            [44.001, 36.001, 450]
        ]))

    def test_invalid_elevation(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36, 400],
            [44.001, 36.001, 99999]
        ]))

    def test_invalid_coordinate(self):
        self.assertIsNone(build_elevation_profile([
            [444, 36, 400],
            [44.001, 36.001, 450]
        ]))

    def test_nan_rejected(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36, float("nan")],
            [44.001, 36.001, 450]
        ]))

    def test_duplicate_point(self):
        p = build_elevation_profile([
            [44, 36, 400],
            [44, 36, 400],
            [44.001, 36.001, 450]
        ])
        self.assertEqual(len(p["samples"]), 2)

    def test_conflicting_duplicate(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36, 400],
            [44, 36, 900],
            [44.001, 36.001, 450]
        ]))

    def test_zero_length(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36, 400],
            [44, 36, 400]
        ]))

    def test_invalid_source(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36, 400],
            [44.001, 36.001, 450]
        ], source=""))

    def test_source_preserved(self):
        p = build_elevation_profile([
            [44, 36, 400],
            [44.001, 36.001, 450]
        ], source="QA")
        self.assertEqual(p["source"], "QA")

    def test_long_segment(self):
        self.assertIsNone(build_elevation_profile([
            [44, 36, 400],
            [45, 37, 450]
        ]))


if __name__ == "__main__":
    unittest.main()
