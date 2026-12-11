"""Atlas coverage regression tests."""

import sqlite3
from contextlib import closing

from atlas_coverage import coverage_summary


def test_atlas_coverage():
    with closing(sqlite3.connect(":memory:")) as db:

        db.execute(
            "CREATE TABLE geographic_peaks (region TEXT)"
        )

        db.execute(
            "CREATE TABLE geographic_places (region TEXT)"
        )

        db.execute(
            "CREATE TABLE public_geo_expansion "
            "(region TEXT, category TEXT)"
        )

        db.execute(
            "INSERT INTO geographic_peaks VALUES ('iq')"
        )

        db.execute(
            "INSERT INTO geographic_places VALUES ('ir')"
        )

        db.execute(
            "INSERT INTO public_geo_expansion "
            "VALUES ('tr', 'waterfall')"
        )

        result = coverage_summary(db)

        assert len(result["regions"]) == 4
        assert result["total_records"] == 3

        assert result["regions"]["iq"]["mountains"] == 1
        assert result["regions"]["ir"]["settlements"] == 1

        assert result["regions"]["tr"]["categories"] == {
            "waterfall": 1
        }

        assert result["regions"]["sy"]["total"] == 0
        assert result["coverage_complete"] is False
        assert result["verified_routes"] is False
        assert result["navigation_verified"] is False
