import pytest

from atlas_geographic_updates import (
    plan_update,
    compare_inventory
)

from atlas_data_sources import MIN_FREE_BYTES

OLD = "a" * 32
NEW = "b" * 32


def test_no_duplicate_download():

    result = plan_update(
        "iq", OLD, OLD,
        1000, MIN_FREE_BYTES + 5000
    )

    assert result["action"] == "unchanged"


def test_new_source_detected():

    result = plan_update(
        "iq", OLD, NEW,
        1000, MIN_FREE_BYTES + 5000
    )

    assert result["action"] == "stage_update"


def test_insufficient_storage():

    result = plan_update(
        "iq", OLD, NEW,
        1000, MIN_FREE_BYTES
    )

    assert result["action"] == "blocked_storage"


@pytest.mark.parametrize("region", [
    "ir", "iq", "tr", "sy"
])
def test_all_regions(region):

    result = plan_update(
        region, OLD, NEW,
        1000, MIN_FREE_BYTES + 5000
    )

    assert result["region"] == region


@pytest.mark.parametrize("checksum", [
    "", "invalid", None, 123, "a" * 31
])
def test_invalid_source_checksum(checksum):

    with pytest.raises(ValueError):

        plan_update(
            "iq", OLD, checksum,
            1000, MIN_FREE_BYTES + 5000
        )


@pytest.mark.parametrize("size", [
    0, -1, True, 10**15
])
def test_invalid_file_size(size):

    with pytest.raises(ValueError):

        plan_update(
            "iq", OLD, NEW,
            size, MIN_FREE_BYTES
        )


def test_no_automatic_publication():

    result = plan_update(
        "iq", OLD, NEW,
        1000, MIN_FREE_BYTES + 5000
    )

    assert result["production_update_allowed"] is False
    assert result["founder_approval_required"] is True
    assert result["existing_data_preserved"] is True
    assert result["download_executed"] is False


def test_geographic_growth():

    result = compare_inventory(
        {"natural=peak": 100},
        {"natural=peak": 150}
    )

    assert result["categories"][
        "natural=peak"
    ]["difference"] == 50


def test_missing_category_requires_review():

    result = compare_inventory(
        {"natural=peak": 100},
        {}
    )

    assert result["review_required"] is True
    assert result["automatic_deletion_allowed"] is False


def test_new_category():

    result = compare_inventory(
        {},
        {"natural=hill": 10}
    )

    assert result["categories"][
        "natural=hill"
    ]["difference"] == 10


def test_identity_comparison_required():

    result = compare_inventory(
        {"natural=peak": 100},
        {"natural=peak": 100}
    )

    assert result["identity_comparison_required"] is True


@pytest.mark.parametrize("count", [
    -1, True, "100", None
])
def test_invalid_inventory_count(count):

    with pytest.raises(ValueError):

        compare_inventory(
            {"natural=peak": count},
            {}
        )
