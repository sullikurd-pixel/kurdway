import pytest

from atlas_extended_collection import (
    build_query,
    valid_bbox,
    validate_response,
    recorded_categories,
    has_recorded_name
)


def test_no_mandatory_name():

    query = build_query(
        [36, 44, 36.05, 44.05]
    )

    assert '["name"]' not in query


def test_no_elevation_requirement():

    query = build_query(
        [36, 44, 36.05, 44.05]
    )

    assert '["ele"]' not in query


@pytest.mark.parametrize("category", [
    "peak", "hill", "saddle", "ridge",
    "cave_entrance", "spring", "wetland",
    "isolated_dwelling", "locality",
    "camp_site", "picnic_site",
    "alpine_hut", "wilderness_hut",
    "path", "footway", "track", "steps"
])
def test_extended_categories(category):

    assert category in build_query(
        [36,44,36.05,44.05]
    )


def test_no_result_quota():

    query = build_query(
        [36,44,36.05,44.05]
    )

    assert query.endswith("out body geom;")


@pytest.mark.parametrize("bbox", [
    [36,44,37,45],
    [36,44,35,45],
    [91,44,92,45],
    [36,181,36.05,182],
    [36,44,36.05],
    [True,44,36.05,44.05],
    [float("nan"),44,36.05,44.05]
])
def test_invalid_bbox(bbox):

    assert not valid_bbox(bbox)

    with pytest.raises(ValueError):
        build_query(bbox)


def test_unnamed_peak():

    element = {
        "type":"node",
        "id":1,
        "tags":{"natural":"peak"}
    }

    data = validate_response({
        "elements":[element]
    })

    assert len(data) == 1

    assert not has_recorded_name(element)

    assert recorded_categories(element) == [
        "peak"
    ]


def test_small_peak_without_height():

    element = {
        "type":"node",
        "id":2,
        "tags":{"natural":"peak"}
    }

    assert validate_response({
        "elements":[element]
    }) == [element]


def test_kurdish_name():

    assert has_recorded_name({
        "tags":{"name:ckb":"شاخ"}
    })


def test_unnamed_hamlet():

    element = {
        "type":"node",
        "id":3,
        "tags":{"place":"hamlet"}
    }

    assert validate_response({
        "elements":[element]
    }) == [element]


def test_incomplete_response_rejected():

    with pytest.raises(ValueError):

        validate_response({
            "remark":"timeout",
            "elements":[]
        })


def test_duplicate_source_identity():

    element = {
        "type":"node",
        "id":1
    }

    with pytest.raises(ValueError):

        validate_response({
            "elements":[element,element]
        })


@pytest.mark.parametrize("osm_id", [
    0,-1,True,"123",None
])
def test_invalid_identity(osm_id):

    with pytest.raises(ValueError):

        validate_response({
            "elements":[{
                "type":"node",
                "id":osm_id
            }]
        })


def test_empty_valid_response():

    assert validate_response({
        "elements":[]
    }) == []
