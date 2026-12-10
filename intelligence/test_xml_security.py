"""Security regression tests for external XML feeds."""

import io
import unittest
from unittest.mock import patch
from defusedxml.common import DefusedXmlException

import engine


SOURCE = {
    "name": "OpenStreetMap Blog",
    "approved": True,
    "url": "https://blog.openstreetmap.org/feed/"
}


class XMLSecurityTests(unittest.TestCase):

    def read(self, raw):

        with patch("engine.build_opener") as factory:

            opener = factory.return_value

            opener.open.return_value = io.BytesIO(raw)

            return engine.read_feed(SOURCE)

    def test_valid_rss(self):

        raw = b"""
        <rss><channel><item>
        <title>Kurdistan mountains</title>
        <link>https://example.invalid/mountain</link>
        </item></channel></rss>
        """

        self.assertEqual(
            self.read(raw),
            [
                (
                    "Kurdistan mountains",
                    "https://example.invalid/mountain"
                )
            ]
        )

    def test_valid_atom(self):

        raw = b"""
        <feed xmlns="http://www.w3.org/2005/Atom">
        <entry>
        <title>Mapping technology</title>
        <link href="https://example.invalid/map"/>
        </entry>
        </feed>
        """

        self.assertEqual(
            self.read(raw),
            [
                (
                    "Mapping technology",
                    "https://example.invalid/map"
                )
            ]
        )

    def test_dtd_rejected(self):

        for encoding in ("utf-8", "utf-16"):

            with self.subTest(encoding=encoding):

                with self.assertRaises(
                    (ValueError, DefusedXmlException)
                ):
                    self.read(
                        "<!DOCTYPE rss><rss/>".encode(
                            encoding
                        )
                    )

    def test_entity_rejected(self):

        raw = (
            '<!DOCTYPE rss [<!ENTITY x "blocked">]>'
            '<rss>&x;</rss>'
        )

        for encoding in ("utf-8", "utf-16"):

            with self.subTest(encoding=encoding):

                with self.assertRaises(
                    (ValueError, DefusedXmlException)
                ):
                    self.read(raw.encode(encoding))

    def test_external_reference_rejected(self):

        raw = (
            '<!DOCTYPE rss SYSTEM '
            '"https://example.invalid/test"><rss/>'
        )

        for encoding in ("utf-8", "utf-16"):

            with self.subTest(encoding=encoding):

                with self.assertRaises(
                    (ValueError, DefusedXmlException)
                ):
                    self.read(raw.encode(encoding))

    def test_oversized_feed_rejected(self):

        with self.assertRaises(ValueError):
            self.read(b"x" * (engine.MAX_BYTES + 1))

    def test_unapproved_feed(self):

        with patch("engine.build_opener") as factory:

            result = engine.read_feed({
                **SOURCE,
                "approved": False
            })

            self.assertEqual(result, [])
            factory.assert_not_called()

    def test_unknown_endpoint_rejected(self):

        with patch("engine.build_opener") as factory:

            with self.assertRaises(ValueError):

                engine.read_feed({
                    **SOURCE,
                    "url": "https://example.invalid/feed"
                })

            factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
