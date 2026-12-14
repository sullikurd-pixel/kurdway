import copy
import secrets

import pytest

from atlas_map_bridge import (
    map_viewport,
    render_feature,
    normalize_map_locale,
    validate_zoom
)

from atlas_geographic_cursor import CursorSigner

from test_atlas_geographic_service_v198d8a import (
    sources,
    BOUNDS
)

SNAPSHOT = "a" * 64


@pytest.fixture
def signer():

    return CursorSigner(secrets.token_bytes(32))


@pytest.fixture
def feature():

    return {
        "type": "Feature",
        "id": "n1",
        "geometry": {
            "type": "Point",
            "coordinates": [44.0, 36.0]
        },
        "properties": {
            "name": None,
            "category": "natural=peak",
            "category_label": "لووتکە",
            "name_status": "kurdish_name_missing",
            "locale": "ckb",
            "source_country": "iq",
            "coordinate_conflict": False,
            "geometry_withheld": False,
            "public_release_approved": False
        }
    }


@pytest.mark.parametrize("locale,expected", [
    ("en", "en"),
    ("ckb", "ckb"),
    ("kmr", "kmr"),
    ("ku", "kmr")
])
def test_language_compatibility(locale, expected):

    assert normalize_map_locale(locale) == expected


@pytest.mark.parametrize("locale", [
    None, [], "", "unknown", "ar"
])
def test_invalid_locale(locale):

    with pytest.raises(ValueError):

        normalize_map_locale(locale)


@pytest.mark.parametrize("zoom", [
    0, 7, 8, 12.5, 18, 24
])
def test_valid_zoom(zoom):

    assert validate_zoom(zoom) == zoom


@pytest.mark.parametrize("zoom", [
    None, True, -1, 25, "12",
    float("nan"), float("inf")
])
def test_invalid_zoom(zoom):

    with pytest.raises(ValueError):

        validate_zoom(zoom)


def test_unnamed_feature_retained(feature):

    result = render_feature(feature)

    assert result["properties"]["name"] is None

    assert result["properties"][
        "display_label"
    ] == "لووتکە"

    assert result["properties"][
        "display_label_is_category"
    ]

    assert not result["properties"]["name_generated"]


def test_named_feature(feature):

    feature["properties"]["name"] = "چیا"

    result = render_feature(feature)

    assert result["properties"]["display_label"] == "چیا"

    assert not result["properties"][
        "display_label_is_category"
    ]


@pytest.mark.parametrize("category", [
    "place=isolated_dwelling",
    "historic=archaeological_site",
    "historic=ruins",
    "amenity=police"
])
def test_sensitive_features(feature, category):

    feature["properties"]["category"] = category

    assert render_feature(feature) is None


def test_coordinate_conflict(feature):

    feature["properties"][
        "coordinate_conflict"
    ] = True

    assert render_feature(feature) is None


def test_withheld_geometry(feature):

    feature["properties"][
        "geometry_withheld"
    ] = True

    assert render_feature(feature) is None


def test_no_geometry(feature):

    feature["geometry"] = None

    assert render_feature(feature) is None


@pytest.mark.parametrize("coordinates", [
    [181, 36],
    [44, 91],
    [True, 36],
    [44],
    [44, 36, 0],
    [float("nan"), 36],
    "44,36"
])
def test_invalid_geometry(feature, coordinates):

    feature["geometry"][
        "coordinates"
    ] = coordinates

    with pytest.raises(ValueError):

        render_feature(feature)


def test_invalid_name(feature):

    feature["properties"]["name"] = "\x00"

    with pytest.raises(ValueError):

        render_feature(feature)


def test_no_mutation(feature):

    original = copy.deepcopy(feature)

    render_feature(feature)

    assert feature == original


def test_no_false_release_approval(feature):

    feature["properties"][
        "public_release_approved"
    ] = True

    with pytest.raises(ValueError):

        render_feature(feature)


def test_low_zoom_deferred(sources, signer):

    result = map_viewport(
        *sources, signer, SNAPSHOT,
        *BOUNDS, zoom=7
    )

    assert result["deferred"]

    assert result["state"] == "zoom_in_required"

    assert result["features"] == []


def test_large_area_deferred(sources, signer):

    result = map_viewport(
        *sources, signer, SNAPSHOT,
        30, 30, 50, 45,
        zoom=10
    )

    assert result["deferred"]


def test_invalid_bounds(sources, signer):

    with pytest.raises(ValueError):

        map_viewport(
            *sources, signer, SNAPSHOT,
            44, 36, 43, 35,
            zoom=12
        )


def test_page_limit(sources, signer):

    with pytest.raises(ValueError):

        map_viewport(
            *sources, signer, SNAPSHOT,
            *BOUNDS, zoom=12,
            limit=201
        )


@pytest.mark.parametrize("locale", [
    "en", "ckb", "kmr", "ku"
])
def test_real_map_bridge(
    sources, signer, locale
):

    result = map_viewport(
        *sources, signer, SNAPSHOT,
        *BOUNDS, zoom=12,
        locale=locale
    )

    assert {
        row["id"]
        for row in result["features"]
    } == {"n1", "n2"}

    assert result["geometry_withheld_count"] == 1

    assert not result["public_release_approved"]


def test_complete_signed_pagination(
    sources, signer
):

    cursor = None
    identities = []

    for _ in range(10):

        result = map_viewport(
            *sources, signer, SNAPSHOT,
            *BOUNDS, zoom=12,
            locale="ckb",
            limit=1,
            cursor=cursor
        )

        identities.extend(
            row["id"]
            for row in result["features"]
        )

        cursor = result["next_cursor"]

        if cursor is None:
            break

    else:

        pytest.fail("Pagination did not finish")

    assert set(identities) == {"n1", "n2"}

    assert len(identities) == 2
