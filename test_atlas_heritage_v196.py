import json
import sqlite3

import pytest

from atlas_destination_engine import destination_record

from atlas_heritage_discovery import (
    classification,
    source_references,
    historical_names,
    heritage_profile,
    discover_heritage
)


@pytest.mark.parametrize("category,tags", [
    ("museum", {"tourism": "museum"}),
    ("castle", {"historic": "castle"}),
    ("ruins", {"historic": "ruins"}),
    ("fort", {"historic": "fort"}),
    ("monument", {"historic": "monument"}),
    ("memorial", {"historic": "memorial"}),
    ("archaeological_site",
     {"historic": "archaeological_site"})
])
def test_explicit_classification(category, tags):

    assert classification(
        category, tags
    ) == "explicit_source_match"


def test_missing_tags():

    assert classification(
        "castle", {}
    ) == "catalogue_category_only"


def test_conflicting_classification():

    assert classification(
        "castle", {"historic": "memorial"}
    ) == "classification_conflict"


def test_unsupported_category():

    assert classification(
        "hospital", {}
    ) == "excluded"


def test_wikidata_reference():

    references = source_references({
        "wikidata": "Q12345"
    })

    assert len(references) == 1

    assert references[0]["url"] == (
        "https://www.wikidata.org/wiki/Q12345"
    )

    assert references[0][
        "independently_verified"
    ] is False


@pytest.mark.parametrize("value", [
    "Q0",
    "Q-123",
    "Q123/other",
    "javascript:alert(1)",
    "https://example.com",
    "Q123;Q456",
    123,
    None
])
def test_invalid_wikidata(value):

    assert source_references({
        "wikidata": value
    }) == []


def test_wikipedia_reference():

    references = source_references({
        "wikipedia": "en:Example Castle"
    })

    assert references[0]["url"] == (
        "https://en.wikipedia.org/wiki/Example_Castle"
    )


@pytest.mark.parametrize("value", [
    "javascript:alert(1)",
    "https://example.com",
    "en:",
    "en:/example",
    "en:https://example.com",
    "en.example.com:Title",
    "en:Unsafe\u202e",
    None
])
def test_invalid_wikipedia(value):

    assert source_references({
        "wikipedia": value
    }) == []


def test_historical_name_preserved():

    names = historical_names({
        "name": "Current",
        "old_name": "Historic name"
    })

    assert len(names) == 1

    assert names[0]["value"] == "Historic name"

    assert names[0][
        "independently_verified"
    ] is False


def test_alternative_not_historical():

    assert historical_names({
        "alt_name": "Alternative"
    }) == []


@pytest.fixture
def catalogue():

    db = sqlite3.connect(":memory:")

    db.execute("""
        CREATE TABLE public_geo_expansion (
            region TEXT,
            osm_type TEXT,
            osm_id INTEGER,
            category TEXT,
            tags TEXT,
            geometry TEXT
        )
    """)

    rows = [
        (
            "iq", 1, "castle",
            {
                "name": "Example Castle",
                "historic": "castle",
                "wikidata": "Q123",
                "start_date": "1800"
            }
        ),
        (
            "iq", 2, "castle",
            {"name": "Second Castle"}
        ),
        (
            "ir", 3, "museum",
            {
                "name": "Example Museum",
                "tourism": "museum"
            }
        ),
        (
            "iq", 4, "ruins",
            {
                "name": "Example Ruins",
                "historic": "ruins"
            }
        ),
        (
            "iq", 5, "castle",
            {
                "name": "Conflicting record",
                "historic": "memorial"
            }
        ),
        (
            "iq", 1, "castle",
            {"name": "Duplicate Castle"}
        )
    ]

    for region, i, category, tags in rows:

        db.execute(
            "INSERT INTO public_geo_expansion VALUES (?,?,?,?,?,?)",
            (
                region, "node", i, category,
                json.dumps(tags),
                '{"type":"Point","coordinates":[44,36]}'
            )
        )

    db.commit()
    db.execute("PRAGMA query_only=ON")

    yield db
    db.close()


def test_read_only_discovery(catalogue):

    data = discover_heritage(catalogue)

    assert data["matching_records"] == 4

    assert len(data["features"]) == 4


def test_duplicate_control(catalogue):

    data = discover_heritage(catalogue)

    assert data["diagnostics"][
        "duplicate_observations"
    ] == 1


def test_conflict_control(catalogue):

    data = discover_heritage(catalogue)

    assert data["diagnostics"][
        "classification_conflicts"
    ] == 1


def test_strict_filter(catalogue):

    data = discover_heritage(
        catalogue, strict=True
    )

    assert len(data["features"]) == 3


def test_category_filter(catalogue):

    data = discover_heritage(
        catalogue, category="castle"
    )

    assert len(data["features"]) == 2


def test_region_filter(catalogue):

    data = discover_heritage(
        catalogue, region="ir"
    )

    assert len(data["features"]) == 1


def test_limit(catalogue):

    assert len(discover_heritage(
        catalogue, limit=1
    )["features"]) == 1


def test_reference_ranking(catalogue):

    data = discover_heritage(catalogue)

    assert data["features"][0][
        "properties"
    ]["name"] == "Example Castle"


@pytest.mark.parametrize("args", [
    {"region": "invalid"},
    {"category": "hospital"},
    {"language": "invalid"},
    {"limit": 0},
    {"limit": 101},
    {"limit": True},
    {"strict": "yes"}
])
def test_invalid_filters(catalogue, args):

    with pytest.raises(ValueError):

        discover_heritage(catalogue, **args)


@pytest.mark.parametrize("flag", [
    "classification_independently_verified",
    "construction_year_verified",
    "historical_facts_verified",
    "cultural_affiliation_verified",
    "unesco_status_verified",
    "opening_hours_verified",
    "entrance_fee_verified",
    "public_access_verified",
    "photography_permission_verified",
    "navigation_verified",
    "access_verified",
    "safety_verified",
    "visit_recommended"
])
def test_no_false_verification(catalogue, flag):

    for feature in discover_heritage(
        catalogue
    )["features"]:

        assert feature["properties"][flag] is False


def test_recorded_date_not_verified(catalogue):

    p = discover_heritage(
        catalogue
    )["features"][0]["properties"]

    assert p["recorded_start_date"] == "1800"

    assert p["construction_year_verified"] is False

    assert p["historical_period"] is None


def test_sensitive_site_review(catalogue):

    rows = discover_heritage(
        catalogue, category="ruins"
    )["features"]

    assert rows[0]["properties"][
        "sensitive_site_review_required"
    ] is True


def test_publication_disabled(catalogue):

    assert discover_heritage(catalogue)[
        "public_release_approved"
    ] is False


def test_source_preserved():

    tags = {
        "name": "Example Castle",
        "historic": "castle",
        "old_name": "Historic name"
    }

    feature = destination_record(
        region="iq",
        osm_type="node",
        osm_id=123,
        category="castle",
        tags=tags,
        longitude=44,
        latitude=36
    )

    original = json.dumps(
        feature, sort_keys=True
    )

    result = heritage_profile(feature, tags)

    assert result["properties"][
        "historical_name_count"
    ] == 1

    assert json.dumps(
        feature, sort_keys=True
    ) == original
