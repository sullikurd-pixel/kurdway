import pytest

from atlas_staging_names import (
    decode_opl,
    decode_tags,
    geographic_name_profile,
    elevation_from_tags,
    safe_text
)


@pytest.mark.parametrize("value,expected", [
    ("Hewlêr", "Hewlêr"),
    ("Şar", "Şar"),
    ("هەولێر", "هەولێر"),
    ("Hewl%C3%", "HewlÃ"),
    ("Hewl%ea%r", "Hewlêr"),
    ("A%20%B", "A B"),
    ("A%2c%B", "A,B"),
    ("A%3d%B", "A=B"),
    ("100%25%", "100%"),
    ("%25%20%25%", "%20%")
])
def test_opl_decoding(value, expected):

    assert decode_opl(value) == expected


def test_tag_separators():

    result = decode_tags(
        "n1 v1 Tname=A%2c%B,ele=1500"
    )

    assert result == {
        "name": "A,B",
        "ele": "1500"
    }


def test_multilingual_tags():

    result = decode_tags(
        "n1 Tname=Hewlêr,"
        "name:ckb=هەولێر,"
        "name:kmr=Hewlêr,"
        "name:en=Erbil"
    )

    assert result["name:ckb"] == "هەولێر"
    assert result["name:kmr"] == "Hewlêr"


def test_empty_tags():

    assert decode_tags("n1 T") == {}


@pytest.mark.parametrize("line", [
    "n1 Tname",
    "n1 Tname=A,name=B",
    "n1 T=A",
    "n1 Tname=A Tname=B"
])
def test_invalid_tags(line):

    with pytest.raises(ValueError):
        decode_tags(line)


@pytest.mark.parametrize("value", [
    "%110000%",
    "%d800%"
])
def test_invalid_unicode(value):

    with pytest.raises(ValueError):
        decode_opl(value)


@pytest.mark.parametrize("value,expected", [
    ("1500", 1500),
    ("2000 m", 2000),
    ("-100", -100),
    ("0", 0),
    ("invalid", None),
    ("NaN", None),
    ("inf", None),
    ("9500", None),
    ("-999", None)
])
def test_elevation(value, expected):

    assert elevation_from_tags(
        {"ele": value}
    ) == expected


@pytest.mark.parametrize("value", [
    "",
    " ",
    "A\u202eB",
    "A\u0000B",
    "A\u2066B",
    "a" * 513,
    None
])
def test_unsafe_names(value):

    assert not safe_text(value)


def test_sorani_selection():

    profile = geographic_name_profile(
        "n1 Tname=Erbil,name:ckb=هەولێر",
        language="ckb",
        country="iq"
    )

    assert profile["name"] == "هەولێر"
    assert profile["name_generated"] is False


def test_kurmanji_selection():

    profile = geographic_name_profile(
        "n1 Tname=Erbil,name:kmr=Hewlêr",
        language="kmr"
    )

    assert profile["name"] == "Hewlêr"


def test_english_selection():

    profile = geographic_name_profile(
        "n1 Tname=هەولێر,name:en=Erbil",
        language="en"
    )

    assert profile["name"] == "Erbil"


def test_unnamed_object_retained():

    profile = geographic_name_profile(
        "n1 Tnatural=peak,ele=1650"
    )

    assert profile["name"] is None
    assert profile["name_available"] is False
    assert profile["elevation_m"] == 1650


def test_historical_names_retained():

    profile = geographic_name_profile(
        "n1 Tname=New,old_name=Old"
    )

    assert any(
        item["value"] == "Old"
        for item in profile["recorded_names"]
    )


def test_alternative_names_retained():

    profile = geographic_name_profile(
        "n1 Tname=Main,alt_name=First;Second"
    )

    values = {
        item["value"]
        for item in profile["recorded_names"]
    }

    assert {"Main", "First", "Second"} <= values


def test_no_generated_translation():

    profile = geographic_name_profile(
        "n1 Tname=Example",
        language="ckb"
    )

    assert profile["name_generated"] is False


def test_no_false_verification():

    result = geographic_name_profile(
        "n1 Tname=Example",
        country="ir"
    )

    for key in (
        "name_independently_verified",
        "region_assignment_verified",
        "navigation_verified",
        "public_release_approved"
    ):

        assert result[key] is False
