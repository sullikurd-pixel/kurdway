"""Offline map naming and frontend regression checks."""

import json
import shutil
import subprocess

from pathlib import Path

import pytest

from atlas_smart_names import smart_name

ROOT = Path(__file__).resolve().parent


def frontend_cases(cases):

    node = shutil.which("node")

    if node is None:
        pytest.skip("Node.js unavailable")

    source = (ROOT / "maps.js").read_text()

    engine = source.split(
        "/* KURDWAY SMART NAME ENGINE V18.8B1 BEGIN */",
        1
    )[1].split(
        "/* KURDWAY SMART NAME ENGINE V18.8B1 END */",
        1
    )[0]

    program = engine + """
const fs = require("fs");
const cases = JSON.parse(fs.readFileSync(0, "utf8"));

const output = cases.map(item =>
    globalThis.kurdwayAtlasName.select(
        item.tags,
        item.language,
        item.fallback || ""
    )
);

console.log(JSON.stringify(output));
"""

    result = subprocess.run(
        [node, "-e", program],
        input=json.dumps(cases, ensure_ascii=False),
        text=True,
        capture_output=True,
        timeout=20,
        check=True
    )

    return json.loads(result.stdout)


@pytest.mark.parametrize("tags,language,expected", [
    (
        {"name:ckb": "ھەولێر", "name": "Erbil"},
        "ckb", "ھەولێر"
    ),
    (
        {"name:kmr": "Hewlêr", "name": "Erbil"},
        "kmr", "Hewlêr"
    ),
    (
        {"name:en": "Erbil", "name:ckb": "هەولێر"},
        "en", "Erbil"
    ),
    (
        {"name:ku": "هەولێر", "name": "Erbil"},
        "ckb", "هەولێر"
    ),
    (
        {"name:ku": "Hewlêr", "name": "Erbil"},
        "kmr", "Hewlêr"
    ),
    (
        {"name:ku": "هەولێر", "name": "Erbil"},
        "kmr", "Erbil"
    ),
    (
        {"name:kmr": "کەرکووک", "name": "Original"},
        "kmr", "Original"
    ),
    (
        {"name:ku": "Hewlêr هەولێر", "name": "Original"},
        "kmr", "Original"
    ),
    (
        {"name:en": "Unsafe\u202e", "name": "Safe"},
        "en", "Safe"
    ),
    (
        {"old_name:ckb": "ناوی کۆن", "name": "Current"},
        "ckb", "Current"
    ),
    (
        {"alt_name:kmr": "Alternative", "name": "Current"},
        "kmr", "Current"
    ),
    (
        {"name:kmr-Latn": "Qamişlo"},
        "kmr", "Qamişlo"
    ),
    (
        {"name:ckb-Arab": "هەولێر"},
        "ckb", "هەولێر"
    ),
    (
        {"official_name:kmr": "Hewlêr", "name:ku": "Hewler"},
        "kmr", "Hewlêr"
    ),
])
def test_frontend_backend_name_parity(
    tags, language, expected
):

    result = frontend_cases([{
        "tags": tags,
        "language": language
    }])[0]

    backend = smart_name(tags, language)

    assert result["name"] == expected
    assert result["name"] == backend["name"]
    assert result["language"] == backend["language"]
    assert result["exact_language"] == backend["exact_language"]


def test_generic_kurdish_not_reclassified():

    row = frontend_cases([{
        "tags": {"name:ku": "Hewlêr"},
        "language": "kmr"
    }])[0]

    assert row["language"] == "ku"
    assert row["exact_language"] is False


def test_navigation_not_verified():

    row = frontend_cases([{
        "tags": {"name:ckb": "هەولێر"},
        "language": "ckb"
    }])[0]

    assert row["navigation_verified"] is False
    assert row["independently_verified"] is False
    assert row["generated"] is False


def test_empty_name_fallback():

    row = frontend_cases([{
        "tags": {},
        "language": "en",
        "fallback": "Unnamed peak"
    }])[0]

    assert row["name"] == "Unnamed peak"
    assert row["source_field"] is None


def test_map_label_uses_shared_engine():

    source = (ROOT / "maps.js").read_text()

    assert "kw_atlas_label:name(f)" in source
    assert "['get','kw_atlas_label']" in source


def test_settlement_uses_shared_engine():

    source = (ROOT / "places-ui.js").read_text()

    assert (
        'globalThis.kurdwayAtlasName.label(p,lang,"OSM")'
        in source
    )


def test_existing_offline_assets():

    source = (ROOT / "maps-sw.js").read_text()

    assert "/maps.js" in source
    assert "/places-ui.js" in source
