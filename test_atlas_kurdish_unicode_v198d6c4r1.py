import sqlite3
from contextlib import closing

import pytest

from atlas_kurdish_display import (
    kurdish_display_profile
)


@pytest.mark.parametrize("original", [
    "\u06be\u06d5\u0648\u0644\u06ce\u0631",
    "\u04bb\u06d5\u0648\u0644\u06ce\u0631",
    "\u0647\u06d5\u0648\u0644\u06ce\u0631"
])
def test_sorani_unicode_preservation(original):

    with closing(sqlite3.connect(":memory:")) as db:

        db.execute("""
            CREATE TABLE geographic_names (
                identity INTEGER,
                original_name TEXT,
                language TEXT,
                name_type TEXT,
                source_field TEXT
            )
        """)

        db.execute("""
            INSERT INTO geographic_names
            VALUES (?, ?, ?, ?, ?)
        """, (
            5, original,
            "ckb", "primary", "name:ckb"
        ))

        db.commit()

        db.execute("PRAGMA query_only=ON")

        result = kurdish_display_profile(
            db, "n1", "ckb"
        )

        # Cyrillic lookalikes may be rejected
        # by the existing script safety check.

        if original.startswith("\u04bb"):

            assert result[
                "proposed_display_name"
            ] is None

        else:

            assert result[
                "proposed_display_name"
            ] == "هەولێر"

            assert result[
                "original_source_name"
            ] == original

        stored = db.execute("""
            SELECT original_name
            FROM geographic_names
        """).fetchone()[0]

        assert stored == original

        assert result[
            "linguistic_review_completed"
        ] is False

        assert result[
            "public_release_approved"
        ] is False
