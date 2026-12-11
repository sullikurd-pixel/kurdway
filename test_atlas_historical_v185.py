"""Historical provenance, identity and safety tests."""

import pytest

from atlas_historical_names import (
    create_historical_name,
    extract_osm_history,
    historical_profile,
    find_historical_names,
    valid_reference,
    valid_object_id,
    historical_search_key
)


def example(**overrides):

    values = {
        "object_id": "node/123",
        "name": "Test historical name",
        "language": "en",
        "source_title": "Test archive",
        "source_reference": "ARCHIVE:TEST-001"
    }

    values.update(overrides)

    return create_historical_name(**values)


def test_source_preservation():

    row = example()

    assert row.source_title == "Test archive"
    assert row.source_reference == "ARCHIVE:TEST-001"


def test_unreviewed_by_default():

    row = example()

    assert row.review_status == "unreviewed"
    assert row.independently_verified is False
    assert row.generated is False


def test_never_navigation_verified():

    assert example().navigation_verified is False


def test_unknown_dates_preserved():

    row = example()

    assert row.valid_from is None
    assert row.valid_until is None


def test_documented_period():

    row = example(
        valid_from=1800,
        valid_until=1900
    )

    assert row.valid_from == 1800
    assert row.valid_until == 1900


def test_bce_year():

    row = example(valid_from=-500)

    assert row.valid_from == -500


@pytest.mark.parametrize("year", [
    0,
    10000,
    -10000,
    True,
    "1900",
    1900.5
])
def test_invalid_year(year):

    with pytest.raises(ValueError):

        example(valid_from=year)


def test_reversed_period():

    with pytest.raises(ValueError):

        example(
            valid_from=1900,
            valid_until=1800
        )


@pytest.mark.parametrize("reference", [
    "",
    "javascript:alert(1)",
    "file:///etc/passwd",
    "http://example.org",
    "https://",
    "https://user:password@example.org",
    "https://example.org/\ninvalid",
    "ARCHIVE:",
    "ISBN:"
])
def test_invalid_reference(reference):

    assert not valid_reference(reference)


@pytest.mark.parametrize("reference", [
    "https://example.org/archive/1",
    "ARCHIVE:TEST-001",
    "ISBN:9780000000000"
])
def test_reference_formats(reference):

    assert valid_reference(reference)


@pytest.mark.parametrize("identity", [
    "node/123",
    "way/123",
    "relation/123"
])
def test_valid_identity(identity):

    assert valid_object_id(identity)


@pytest.mark.parametrize("identity", [
    "",
    "node/0",
    "node/-123",
    "unknown/123",
    "node/1/2",
    None
])
def test_invalid_identity(identity):

    assert not valid_object_id(identity)


def test_current_name_never_replaced():

    tags = {
        "name": "Current name",
        "old_name": "Historical name"
    }

    profile = historical_profile(
        "node/123", tags
    )

    assert tags["name"] == "Current name"

    assert profile[
        "current_name_replaced"
    ] is False

    assert profile[
        "historical_name_count"
    ] == 1


def test_alternative_not_historical():

    records = extract_osm_history(
        "node/123",
        {"alt_name": "Alternative name"}
    )

    assert not records


def test_local_name_not_historical():

    assert not extract_osm_history(
        "node/123",
        {"loc_name": "Local name"}
    )


def test_osm_provenance():

    row = extract_osm_history(
        "node/123",
        {"old_name:ckb": "ناوی کۆن"}
    )[0]

    assert row.language == "ckb"
    assert row.source_field == "old_name:ckb"

    assert row.source_reference == (
        "https://www.openstreetmap.org/node/123"
    )


def test_no_fabricated_history():

    profile = historical_profile(
        "node/123",
        {"name": "Current name"}
    )

    assert profile["historical_names"] == []
    assert profile["historical_coverage_complete"] is False


def test_exact_search():

    row = example()

    assert find_historical_names(
        [row], "Test historical name"
    ) == (row,)


def test_unrelated_search():

    assert not find_historical_names(
        [example()], "Unrelated name"
    )


def test_sorani_keyboard_search():

    row = example(
        name="ھەولێر",
        language="ckb"
    )

    assert find_historical_names(
        [row], "هەولێر"
    ) == (row,)


def test_kurmanji_letters_preserved():

    assert historical_search_key("Hewlêr") != (
        historical_search_key("Hewler")
    )


def test_language_filter():

    row = example()

    assert not find_historical_names(
        [row],
        "Test",
        language="ckb"
    )


def test_distinct_sources_preserved():

    rows = [
        example(source_reference="ARCHIVE:001"),
        example(source_reference="ARCHIVE:002")
    ]

    assert len(
        find_historical_names(rows, "Test")
    ) == 2


def test_identical_records_deduplicated():

    row = example()

    assert len(
        find_historical_names(
            [row, row], "Test"
        )
    ) == 1


def test_distinct_geographic_objects():

    rows = [
        example(object_id="node/123"),
        example(object_id="way/123")
    ]

    assert len(
        find_historical_names(rows, "Test")
    ) == 2


def test_historical_periods_preserved():

    rows = [
        example(valid_from=1800),
        example(valid_from=1900)
    ]

    assert len(
        find_historical_names(rows, "Test")
    ) == 2


def test_result_limit():

    rows = [
        example(object_id="node/123"),
        example(object_id="node/124")
    ]

    assert len(
        find_historical_names(
            rows, "Test", limit=1
        )
    ) == 1


def test_invalid_result_limit():

    with pytest.raises(ValueError):

        find_historical_names(
            [example()], "Test", limit=1000
        )


def test_bidi_override_rejected():

    with pytest.raises(ValueError):

        example(name="Historical\u202e")


def test_missing_source_rejected():

    with pytest.raises(ValueError):

        example(source_title="")


def test_original_input_preserved():

    tags = {"old_name": "Historical name"}

    before = tags.copy()

    extract_osm_history("node/123", tags)

    assert tags == before
