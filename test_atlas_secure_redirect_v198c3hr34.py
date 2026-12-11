from email.message import Message

import pytest

from atlas_secure_redirect import (
    resolve_extract,
    validated_destination
)

BASE = (
    "https://download.geofabrik.de"
    "/asia/iran/iran"
)

ORIGINAL = BASE + "-latest.osm.pbf"
DATED = BASE + "-261210.osm.pbf"


def headers(**values):

    result = Message()

    for key, value in values.items():
        result[key.replace("_", "-")] = value

    return result


def test_direct_response():

    result = resolve_extract(
        ORIGINAL,
        lambda url: (
            200,
            headers(Content_Length="1000")
        )
    )

    assert result["bytes"] == 1000
    assert result["url"] == ORIGINAL


@pytest.mark.parametrize("code", [
    301, 302, 303, 307, 308
])
def test_approved_redirect(code):

    calls = []

    def transport(url):

        calls.append(url)

        if url == ORIGINAL:

            return code, headers(
                Location=DATED
            )

        return 200, headers(
            Content_Length="1000"
        )

    result = resolve_extract(
        ORIGINAL, transport
    )

    assert result["url"] == DATED

    assert calls == [
        ORIGINAL, DATED
    ]


def test_relative_redirect():

    def transport(url):

        if url == ORIGINAL:

            return 307, headers(
                Location="iran-261210.osm.pbf"
            )

        return 200, headers(
            Content_Length="1000"
        )

    result = resolve_extract(
        ORIGINAL, transport
    )

    assert result["url"] == DATED


@pytest.mark.parametrize("destination", [
    "https://evil.example/file.osm.pbf",
    "http://download.geofabrik.de/asia/iran/iran-261210.osm.pbf",
    "file:///etc/passwd",
    "https://localhost/file",
    "https://download.geofabrik.de/asia/iraq/iraq-261210.osm.pbf",
    DATED + "?unexpected=1",
    DATED + "#fragment",
    BASE + "-261210.osm.pbf.exe",
    BASE + "-unknown.osm.pbf"
])
def test_untrusted_destination(destination):

    calls = []

    def transport(url):

        calls.append(url)

        return 307, headers(
            Location=destination
        )

    with pytest.raises(ValueError):

        resolve_extract(
            ORIGINAL,
            transport
        )

    assert calls == [ORIGINAL]


def test_loop_blocked():

    with pytest.raises(
        RuntimeError,
        match="loop"
    ):

        resolve_extract(
            ORIGINAL,
            lambda url: (
                307,
                headers(Location=ORIGINAL)
            )
        )


def test_missing_location():

    with pytest.raises(RuntimeError):

        resolve_extract(
            ORIGINAL,
            lambda url: (
                307, headers()
            )
        )


def test_duplicate_location():

    value = headers(Location=DATED)

    value["Location"] = ORIGINAL

    with pytest.raises(RuntimeError):

        resolve_extract(
            ORIGINAL,
            lambda url: (
                307, value
            )
        )


@pytest.mark.parametrize("value", [
    "-1", "unknown", "", "1.5"
])
def test_invalid_content_length(value):

    with pytest.raises(RuntimeError):

        resolve_extract(
            ORIGINAL,
            lambda url: (
                200,
                headers(Content_Length=value)
            )
        )


def test_redirect_limit():

    counter = 0

    def transport(url):

        nonlocal counter

        counter += 1

        return 307, headers(
            Location=BASE
            + f"-{counter:06d}.osm.pbf"
        )

    with pytest.raises(
        RuntimeError,
        match="limit"
    ):

        resolve_extract(
            ORIGINAL,
            transport
        )

    assert counter == 6


def test_approved_path():

    assert validated_destination(
        DATED, ORIGINAL
    ) == DATED
