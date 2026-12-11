import sqlite3

import pytest

from atlas_unified_registry import (
    initialize_registry,
    import_observations
)

from atlas_geographic_provenance import (
    identity_provenance,
    region_display
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_registry(connection)

    import_observations(
        connection,
        [
            ("ir", "n100"),
            ("iq", "n100"),
            ("tr", "w100")
        ],
        "terrain"
    )

    import_observations(
        connection,
        [("ir", "n100")],
        "settlement_nature"
    )

    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


@pytest.mark.parametrize(
    "country,name,subtitle",
    [
        ("ir", "Rojhelat", "Iranian Kurdistan"),
        ("iq", "Başûr", "Iraqi Kurdistan"),
        ("tr", "Bakur", "Turkish Kurdistan"),
        ("sy", "Rojava", "Syrian Kurdistan")
    ]
)
def test_approved_region_labels(
    country, name, subtitle
):

    assert region_display(country) == {
        "name": name,
        "subtitle": subtitle
    }


def test_region_labels_are_independent():

    result = region_display("ir")

    result["name"] = "Changed"

    assert region_display("ir")["name"] == "Rojhelat"


def test_cross_country_provenance(db):

    result = identity_provenance(db, "n100")

    assert result["source_country_codes"] == [
        "ir", "iq"
    ]

    assert result["observation_count"] == 3
    assert result["cross_country"] is True


def test_cross_source_provenance(db):

    result = identity_provenance(db, "n100")

    assert set(result["source_groups"]) == {
        "terrain",
        "settlement_nature"
    }

    assert result["cross_source"] is True


def test_object_types_remain_distinct(db):

    result = identity_provenance(db, "w100")

    assert result["observation_count"] == 1
    assert result["source_country_codes"] == ["tr"]


def test_missing_identity(db):

    assert identity_provenance(
        db, "r999"
    ) is None


@pytest.mark.parametrize(
    "identity",
    ["", "n0", "n-1", "n100 OR 1=1", None]
)
def test_invalid_identity(db, identity):

    with pytest.raises(ValueError):
        identity_provenance(db, identity)


def test_invalid_region():

    with pytest.raises(ValueError):
        region_display("unknown")


def test_no_false_geographic_claims(db):

    result = identity_provenance(db, "n100")

    for field in (
        "source_country_group_pairs_verified",
        "geographic_content_verified",
        "region_assignment_verified",
        "navigation_verified",
        "public_release_approved"
    ):

        assert result[field] is False


def test_source_attribution(db):

    result = identity_provenance(db, "n100")

    assert result["source"] == "OpenStreetMap"
    assert result["license"] == "ODbL-1.0"
