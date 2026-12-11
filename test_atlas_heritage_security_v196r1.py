from urllib.parse import urlparse

import pytest

from atlas_heritage_discovery import (
    source_references,
    WIKIPEDIA_EDITIONS
)


@pytest.mark.parametrize("language", [
    "javascript",
    "vbscript",
    "data",
    "file",
    "ftp",
    "http",
    "https",
    "mailto",
    "unknown",
    "localhost",
    "example",
    "en.example.com",
    "en@evil",
    "en/evil",
    "en%2f"
])
def test_reject_invalid_editions(language):

    assert source_references({
        "wikipedia": language + ":Example"
    }) == []


@pytest.mark.parametrize("language", [
    "en", "ckb", "ku", "fa",
    "ar", "tr", "no", "sv"
])
def test_supported_editions(language):

    refs = source_references({
        "wikipedia": language + ":Example"
    })

    assert len(refs) == 1

    parsed = urlparse(refs[0]["url"])

    assert parsed.scheme == "https"

    assert parsed.hostname == (
        language + ".wikipedia.org"
    )

    assert refs[0]["independently_verified"] is False


def test_all_approved_editions():

    for language in WIKIPEDIA_EDITIONS:

        refs = source_references({
            "wikipedia": language + ":Example"
        })

        assert len(refs) == 1

        parsed = urlparse(refs[0]["url"])

        assert parsed.scheme == "https"

        assert parsed.hostname == (
            language + ".wikipedia.org"
        )

        assert parsed.username is None
        assert parsed.password is None


def test_unicode_title():

    refs = source_references({
        "wikipedia": "ckb:هەولێر"
    })

    assert len(refs) == 1

    assert refs[0]["url"].startswith(
        "https://ckb.wikipedia.org/wiki/"
    )


def test_original_failure():

    assert source_references({
        "wikipedia": "javascript:alert(1)"
    }) == []


def test_wikidata_unchanged():

    refs = source_references({
        "wikidata": "Q12345"
    })

    assert refs[0]["url"] == (
        "https://www.wikidata.org/wiki/Q12345"
    )
