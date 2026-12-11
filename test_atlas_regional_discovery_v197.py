import pytest

from atlas_destination_engine import destination_record

from atlas_regional_discovery import (
    INTERESTS,
    eligible_candidate,
    explain_candidate,
    balanced_selection,
    discover_region,
    valid_preferences
)


def make(i=1, category="mountain",
         region="iq", name="Example",
         lon=44):

    return destination_record(
        region=region,
        osm_type="node",
        osm_id=i,
        category=category,
        tags={"name": name},
        longitude=lon,
        latitude=36
    )


@pytest.mark.parametrize(
    "interest", sorted(INTERESTS)
)
def test_valid_interests(interest):

    valid_preferences(
        "all", interest, "en", 20
    )


@pytest.mark.parametrize("args", [
    ("invalid", "mixed", "en", 20),
    ("all", "invalid", "en", 20),
    ("all", "mixed", "invalid", 20),
    ("all", "mixed", "en", 0),
    ("all", "mixed", "en", 51),
    ("all", "mixed", "en", True)
])
def test_invalid_preferences(args):

    with pytest.raises(ValueError):
        valid_preferences(*args)


def test_mountain_interest():

    assert eligible_candidate(
        make(), "mountains"
    )


def test_unrelated_category_excluded():

    assert not eligible_candidate(
        make(category="lake"),
        "mountains"
    )


@pytest.mark.parametrize("category", [
    "ruins", "archaeological_site"
])
def test_sensitive_sites_excluded(category):

    assert not eligible_candidate(
        make(category=category),
        "heritage"
    )


@pytest.mark.parametrize("name", [
    "Alramla pharmacy",
    "Example Hospital",
    "Shopping Mall",
    "Public Fountain"
])
def test_suspicious_names_excluded(name):

    assert not eligible_candidate(
        make(name=name, category="hot_spring"),
        "nature"
    )


def test_no_duplicate_results():

    f = make()

    result = balanced_selection(
        [f, f, f], "mixed"
    )

    assert len(result) == 1


def test_balanced_regions():

    rows = [
        make(i=1, region="iq"),
        make(i=2, region="iq"),
        make(i=3, region="ir"),
        make(i=4, region="tr"),
        make(i=5, region="sy")
    ]

    result = balanced_selection(
        rows, "mixed", limit=4
    )

    assert len({
        f["properties"]["region"]
        for f in result
    }) == 4


def test_balanced_categories():

    rows = [
        make(i=1),
        make(i=2),
        make(i=3, category="lake"),
        make(i=4, category="waterfall")
    ]

    result = balanced_selection(
        rows, "mixed", limit=3
    )

    assert len({
        f["properties"]["category"]
        for f in result
    }) == 3


def test_original_not_modified():

    feature = make()

    result = explain_candidate(
        feature, "mountains"
    )

    assert "selection_reasons" not in (
        feature["properties"]
    )

    assert result["geometry"] == (
        feature["geometry"]
    )


def test_explanations():

    p = explain_candidate(
        make(), "mixed"
    )["properties"]

    assert "matches_selected_interest" in (
        p["selection_reasons"]
    )

    assert "mapped_source_available" in (
        p["selection_reasons"]
    )


@pytest.mark.parametrize("flag", [
    "personal_tracking_used",
    "popularity_known",
    "rarity_verified",
    "photography_quality_verified",
    "navigation_verified",
    "access_verified",
    "safety_verified",
    "visit_recommended",
    "public_release_approved"
])
def test_no_false_claims(flag):

    p = explain_candidate(
        make(), "mixed"
    )["properties"]

    assert p[flag] is False


def test_empty_results():

    assert balanced_selection(
        [], "mixed"
    ) == []


def test_result_limit():

    rows = [
        make(i=i)
        for i in range(1, 10)
    ]

    assert len(balanced_selection(
        rows, "mixed", limit=3
    )) == 3


def test_deterministic_order():

    rows = [
        make(i=1, lon=44),
        make(i=2, lon=45),
        make(i=3, category="lake")
    ]

    assert balanced_selection(
        rows, "mixed"
    ) == balanced_selection(
        list(reversed(rows)), "mixed"
    )


def test_mountain_engine_integration(monkeypatch):

    def fake(db, **kwargs):

        return {
            "features": [
                make(region=kwargs["region"])
            ]
        }

    monkeypatch.setattr(
        "atlas_regional_discovery.discover_mountains",
        fake
    )

    result = discover_region(
        None,
        region="iq",
        interest="mountains"
    )

    assert result["returned"] == 1

    assert result["coverage_complete"] is False

    assert result["public_release_approved"] is False


def test_heritage_sensitive_filter(monkeypatch):

    calls = []

    def fake(db, **kwargs):

        calls.append(kwargs["category"])

        return {"features": []}

    monkeypatch.setattr(
        "atlas_regional_discovery.discover_heritage",
        fake
    )

    discover_region(
        None,
        region="iq",
        interest="heritage"
    )

    assert "ruins" not in calls

    assert "archaeological_site" not in calls

    assert "museum" in calls


def test_conflicting_source_excluded():

    f = make(category="lake")

    f["properties"]["classification"] = (
        "classification_conflict"
    )

    assert not eligible_candidate(
        f, "nature"
    )
