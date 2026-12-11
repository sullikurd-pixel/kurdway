import pytest

from atlas_trail_inventory import (
    trail_inventory,
    expressions,
    ALLOWED
)


@pytest.mark.parametrize("tag", [
    "highway=path",
    "highway=footway",
    "highway=track",
    "highway=steps",
    "highway=bridleway",
    "highway=trailhead",
    "route=hiking",
    "route=foot"
])
def test_unnamed_trail_retained(tag):

    prefix = (
        "r" if tag.startswith("route=")
        else "w"
    )

    result = trail_inventory([
        f"{prefix}1 T{tag}"
    ])

    assert result["matching_objects"] == 1

    assert result[
        "unnamed_categories"
    ][tag] == 1


def test_small_trail_retained():

    result = trail_inventory([
        "w1 Thighway=path Nn1,n2"
    ])

    assert result["matching_objects"] == 1

    assert result["minimum_length_filter"] is False


def test_multiple_categories():

    result = trail_inventory([
        "w1 Thighway=path,route=foot Nn1,n2"
    ])

    assert result["matching_objects"] == 1

    assert len(result["category_counts"]) == 2


def test_non_trail_excluded():

    result = trail_inventory([
        "n1 Tnatural=peak x44 y36"
    ])

    assert result["matching_objects"] == 0


def test_duplicate_identity():

    with pytest.raises(ValueError):

        trail_inventory([
            "w1 Thighway=path",
            "w1 Thighway=path"
        ])


def test_object_types_separate():

    result = trail_inventory([
        "n1 Thighway=trailhead x44 y36",
        "w1 Thighway=path Nn1,n2",
        "r1 Troute=hiking Mw1@"
    ])

    assert result["matching_objects"] == 3


def test_no_name_requirement():

    assert all(
        "name=" not in value
        for value in expressions()
    )


def test_no_false_safety_claims():

    result = trail_inventory([])

    for key in (
        "geometry_reconstructed",
        "routing_graph_built",
        "access_verified",
        "navigation_verified",
        "safety_verified",
        "coverage_complete",
        "public_release_approved"
    ):

        assert result[key] is False
