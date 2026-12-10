import tempfile
import unittest
from pathlib import Path

from engine import classify, init_db, save_item, valid_url


class IntelligenceTests(unittest.TestCase):

    def test_mountains(self):
        self.assertEqual(
            classify("Kurdistan mountain hiking"),
            "nature"
        )

    def test_sorani(self):
        self.assertEqual(
            classify("چیاکانی کوردستان"),
            "nature"
        )

    def test_technology(self):
        self.assertEqual(
            classify("MapLibre routing update"),
            "technology"
        )

    def test_safety(self):
        self.assertEqual(
            classify("Kurdistan wildfire warning"),
            "safety_review"
        )

    def test_unrelated(self):
        self.assertIsNone(classify("Football results"))

    def test_https(self):
        self.assertTrue(valid_url("https://example.com"))

    def test_insecure_url(self):
        self.assertFalse(valid_url("http://example.com"))

    def test_duplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            db = init_db(Path(folder) / "test.db")

            self.assertTrue(save_item(
                db, "QA", "Kurdistan hiking",
                "https://example.com/1"
            ))

            self.assertFalse(save_item(
                db, "QA", "Kurdistan hiking",
                "https://example.com/1"
            ))

            status = db.execute(
                "SELECT publication_status FROM discoveries"
            ).fetchone()[0]

            self.assertEqual(status, "pending_review")
            db.close()


if __name__ == "__main__":
    unittest.main()
