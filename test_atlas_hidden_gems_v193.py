import math

import pytest

from atlas_destination_engine import destination_record

from atlas_hidden_gems import (
    distance_km,
    eligible,
    select_diverse,
    discover_hidden_gems,
    HIDDEN_CATEGORIES
)


def make(i=1, category="mountain",
         region="iq", lon=44.0, lat=36.0):

    return destination_record(
        region=region,
        osm_type="node",
        osm_id=i,
        category=category,
        tags={"name": f"Destination {i}"},
        longitude=lon,
        latitude=lat
    )


def test_same_position():

    assert distance_km(
        [44, 36], [44, 36]
    ) == 0


def test_one_degree():

    assert 110 < distance_km(
        [0, 0], [0, 1]
    ) < 112


def test_distance_symmetry():

    assert math.isclose(
        distance_km([44, 36], [45, 37]),
        distance_km([45, 37], [44, 36])
    )


def test_antimeridian():

    assert 200 < distance_km(
        [179, 0], [-179, 0]
    ) < 250


def test_invalid_distance():

    with pytest.raises(ValueError):

        distance_km([181, 0], [0, 0])


@pytest.mark.parametrize(
    "category", sorted(HIDDEN_CATEGORIES)
)
def test_eligible_categories(category):

    assert eligible(
        make(category=category)
    )


@pytest.mark.parametrize("category", [
    "city", "village", "museum", "castle",
    "memorial", "ruins"
])
def test_excluded_categories(category):

    assert not eligible(
        make(category=category)
    )


@pytest.mark.parametrize("feature", [
    None, {}, [], {"properties": {}}
])
def test_invalid_features(feature):

    assert not eligible(feature)


def test_duplicate_removal():

    f = make()

    assert len(
        select_diverse([f, f, f])
    ) == 1


def test_category_diversity():

    rows = [
        make(i=1, lon=44),
        make(i=2, lon=45),
        make(i=3, category="lake", lon=46)
    ]

    selected = select_diverse(rows, limit=2)

    assert len({
        f["properties"]["category"]
        for f in selected
    }) == 2


def test_geographic_diversity():

    rows = [
        make(i=1, lon=44),
        make(i=2, lon=44.001),
        make(i=3, lon=46)
    ]

    selected = select_diverse(
        rows, limit=2
    )

    assert [f["id"] for f in selected] == [
        "osm:node:1",
        "osm:node:3"
    ]


def test_regional_diversity():

    rows = [
        make(i=1, region="iq", lon=44),
        make(i=2, region="iq", lon=45),
        make(i=3, region="ir", lon=46)
    ]

    selected = select_diverse(rows, limit=2)

    assert len({
        f["properties"]["region"]
        for f in selected
    }) == 2


def test_source_not_modified():

    original = make()

    result = select_diverse([original])[0]

    assert "discovery_type" not in (
        original["properties"]
    )

    assert result["geometry"] == original["geometry"]


@pytest.mark.parametrize("flag", [
    "popularity_known",
    "rarity_verified",
    "hidden_gem_verified",
    "navigation_verified",
    "access_verified",
    "safety_verified",
    "visit_recommended"
])
def test_no_false_claims(flag):

    result = select_diverse([make()])[0]

    assert result["properties"][flag] is False


def test_review_required():

    result = select_diverse([make()])[0]

    assert result["properties"][
        "field_review_required"
    ] is True


@pytest.mark.parametrize("limit", [
    0, 51, -1, True, "20"
])
def test_invalid_limit(limit):

    with pytest.raises(ValueError):

        select_diverse([], limit=limit)


@pytest.mark.parametrize("spacing", [
    -1, 101, float("nan"), float("inf"), True
])
def test_invalid_spacing(spacing):

    with pytest.raises(ValueError):

        select_diverse([], min_spacing_km=spacing)


def test_empty_results():

    assert select_diverse([]) == []


def test_deterministic_order():

    rows = [
        make(i=1, lon=44),
        make(i=2, lon=45),
        make(i=3, category="lake", lon=46)
    ]

    assert select_diverse(rows) == (
        select_diverse(list(reversed(rows)))
    )


def test_discovery_integration(monkeypatch):

    calls = []

    def fake(db, region, group, language, limit):

        calls.append((region, group, language))

        return {
            "features": [
                make(region=region)
            ]
        }

    monkeypatch.setattr(
        "atlas_hidden_gems.discover_destinations",
        fake
    )

    result = discover_hidden_gems(
        None,
        region="iq",
        language="ckb"
    )

    assert len(calls) == 3
    assert len(result["features"]) == 1
    assert result["coverage_complete"] is False


@pytest.mark.parametrize("args", [
    {"region": "invalid"},
    {"language": "invalid"},
    {"limit": 51},
    {"limit": True}
])
def test_invalid_discovery_filters(args):

    with pytest.raises(ValueError):

        discover_hidden_gems(None, **args)
