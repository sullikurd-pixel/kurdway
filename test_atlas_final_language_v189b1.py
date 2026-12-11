"""Final profile and search-language integration checks."""

import json
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent


def run_js(source, expression):

    program = (
        source
        + "\nconsole.log(JSON.stringify("
        + expression
        + "));"
    )

    result = subprocess.run(
        ["node", "-e", program],
        text=True,
        capture_output=True,
        check=True,
        timeout=15
    )

    return json.loads(result.stdout)


def profile_engine():

    source = (ROOT / "maps.js").read_text()

    engine = source.split(
        "/* KURDWAY SMART NAME ENGINE V18.8B1 BEGIN */",
        1
    )[1].split(
        "/* KURDWAY SMART NAME ENGINE V18.8B1 END */",
        1
    )[0]

    helper = source.split(
        "/* KURDWAY PROFILE NAME PROVENANCE V18.9B1 */",
        1
    )[1].split(
        "/* END KURDWAY PROFILE NAME PROVENANCE */",
        1
    )[0]

    return engine + helper


@pytest.mark.parametrize("tags,lang,expected", [
    (
        {"name:kmr": "Hewlêr"},
        "kmr",
        "Hewlêr"
    ),
    (
        {"name:ckb": "هەولێر"},
        "ckb",
        "هەولێر"
    ),
    (
        {"name:ku": "Hewlêr"},
        "kmr",
        "Hewlêr · Kurdish, dialect not confirmed"
    ),
    (
        {"name:ku": "هەولێر"},
        "ckb",
        "هەولێر · Kurdish, dialect not confirmed"
    ),
    (
        {"name:ku": "هەولێر"},
        "kmr",
        "Not recorded"
    ),
    (
        {"name:ku": "Hewlêr"},
        "ckb",
        "Not recorded"
    ),
    (
        {"name": "Erbil"},
        "kmr",
        "Not recorded"
    ),
    (
        {"name:kmr": "Unsafe\u202e"},
        "kmr",
        "Not recorded"
    ),
    (
        {"old_name:kmr": "Historical"},
        "kmr",
        "Not recorded"
    ),
    (
        {},
        "ckb",
        "Not recorded"
    )
])
def test_profile_language(tags, lang, expected):

    expression = "atlasProfileLanguage(" + (
        json.dumps(tags, ensure_ascii=False)
    ) + "," + json.dumps(lang) + ")"

    assert run_js(
        profile_engine(),
        expression
    ) == expected


def outdoor_engine():

    source = (ROOT / "outdoor.html").read_text()

    return source.split(
        "function atlasOutdoorSearchLanguage(){",
        1
    )[1].split(
        "async function lookup(q,signal){",
        1
    )[0]


@pytest.mark.parametrize("stored,document,expected", [
    ("ku", "en", "kmr"),
    ("ckb", "en", "ckb"),
    ("kmr", "en", "kmr"),
    ("en", "ckb", "en"),
    (None, "ckb", "ckb"),
    ("invalid", "en", "en"),
    ("fa", "en", "fa")
])
def test_outdoor_search_language(
    stored, document, expected
):

    source = (
        "const document={documentElement:{lang:"
        + json.dumps(document)
        + "}};\n"
        + "const localStorage={getItem:()=>"
        + json.dumps(stored)
        + "};\n"
        + "function atlasOutdoorSearchLanguage(){"
        + outdoor_engine()
    )

    assert run_js(
        source,
        "atlasOutdoorSearchLanguage()"
    ) == expected


def test_map_search_language():

    source = (
        ROOT / "map-expansion.js"
    ).read_text()

    assert (
        "language:el('language').value==='ku'"
        "?'kmr':el('language').value"
    ) in source


def test_outdoor_request_connected():

    source = (
        ROOT / "outdoor.html"
    ).read_text()

    assert (
        "language:atlasOutdoorSearchLanguage()"
    ) in source


def test_profile_functions_connected():

    source = (ROOT / "maps.js").read_text()

    assert (
        "['Sorani',atlasProfileLanguage(p,'ckb')]"
    ) in source

    assert (
        "['Kurmanji',atlasProfileLanguage(p,'kmr')]"
    ) in source


def test_cache_version():

    source = (ROOT / "maps-sw.js").read_text()

    assert "kurdway-map-shell-v23" in source
