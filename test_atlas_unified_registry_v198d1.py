import sqlite3

import pytest

from atlas_unified_registry import (
    encode_identity,
    decode_identity,
    initialize_registry,
    import_observations,
    registry_summary
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_registry(connection)

    yield connection

    connection.close()


@pytest.mark.parametrize("identity", [
    "n1", "w1", "r1",
    "n123456789",
    "w987654321",
    "r999999999999999999"
])
def test_identity_roundtrip(identity):

    assert decode_identity(
        encode_identity(identity)
    ) == identity


@pytest.mark.parametrize("identity", [
    "", "n0", "n-1", "x123",
    "node123", "n1 OR 1=1",
    "n0001", None, 123,
    "n9999999999999999999999999"
])
def test_invalid_identity(identity):

    with pytest.raises(ValueError):
        encode_identity(identity)


def test_osm_object_types_distinct():

    assert len({
        encode_identity("n100"),
        encode_identity("w100"),
        encode_identity("r100")
    }) == 3


def test_cross_country_deduplication(db):

    import_observations(
        db,
        [("ir", "n1"), ("iq", "n1")],
        "terrain"
    )

    result = registry_summary(db)

    assert result["unique_identities"] == 1
    assert result["observations"] == 2
    assert result["cross_country_identities"] == 1


def test_cross_source_deduplication(db):

    import_observations(
        db, [("tr", "n1")], "terrain"
    )

    import_observations(
        db, [("tr", "n1")], "trail"
    )

    result = registry_summary(db)

    assert result["unique_identities"] == 1
    assert result["observations"] == 2
    assert result["cross_source_identities"] == 1


def test_unequal_country_counts_preserved(db):

    import_observations(
        db,
        [
            ("ir", "n1"),
            ("ir", "n2"),
            ("ir", "n3"),
            ("sy", "n4")
        ],
        "terrain"
    )

    result = registry_summary(db)

    assert result["country_counts"]["ir"] == 3
    assert result["country_counts"]["sy"] == 1
    assert result["country_counts"]["iq"] == 0

    assert result["regional_quota_used"] is False


def test_names_not_required(db):

    import_observations(
        db,
        [("iq", "n100")],
        "terrain"
    )

    assert registry_summary(db)[
        "unique_identities"
    ] == 1


def test_invalid_country_rolls_back(db):

    with pytest.raises(ValueError):

        import_observations(
            db,
            [
                ("ir", "n1"),
                ("unknown", "n2")
            ],
            "terrain",
            batch_size=1
        )

    assert registry_summary(db)[
        "unique_identities"
    ] == 0


def test_invalid_source(db):

    with pytest.raises(ValueError):

        import_observations(
            db,
            [("ir", "n1")],
            "unknown"
        )


def test_no_false_verification(db):

    result = registry_summary(db)

    for key in (
        "coverage_complete",
        "region_assignment_verified",
        "navigation_verified",
        "public_release_approved"
    ):

        assert result[key] is False
