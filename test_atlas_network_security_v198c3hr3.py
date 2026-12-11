import pytest

from atlas_network_security import (
    validate_source_url,
    NoRedirectHandler
)

from atlas_data_sources import (
    SOURCES,
    source_url,
    curl_command
)


@pytest.mark.parametrize("region", sorted(SOURCES))
def test_provider_urls(region):

    url = source_url(region)

    assert validate_source_url(
        url, "download.geofabrik.de"
    ) == url


@pytest.mark.parametrize("url", [
    "http://download.geofabrik.de/file",
    "file:///etc/passwd",
    "ftp://download.geofabrik.de/file",
    "https://localhost/file",
    "https://127.0.0.1/file",
    "https://download.geofabrik.de.evil.com/file",
    "https://evil.com/download.geofabrik.de",
    "https://download.geofabrik.de@evil.com/file",
    "https://user@download.geofabrik.de/file",
    "https://user:pass@download.geofabrik.de/file",
    "https://download.geofabrik.de:8080/file",
    "https://download.geofabrik.de/file#fragment",
    "https://download.geofabrik.de\\@evil.com/file",
    "https://download.geofabrik.de/\nfile",
    "https://download.geofabrik.de/\tfile",
    "https://download.geofabrik.de:invalid/file",
    "",
    None,
    123
])
def test_reject_untrusted_urls(url):

    with pytest.raises(ValueError):

        validate_source_url(
            url, "download.geofabrik.de"
        )


def test_wrong_expected_host():

    with pytest.raises(ValueError):

        validate_source_url(
            "https://evil.com/file",
            "evil.com"
        )


def test_overpass_source():

    url = "https://overpass-api.de/api/interpreter"

    assert validate_source_url(
        url, "overpass-api.de"
    ) == url


def test_curl_configuration_disabled():

    command = curl_command()

    assert command[1] == "--disable"


def test_curl_redirect_disabled():

    command = curl_command()

    assert "--location" not in command

    index = command.index("--max-redirs")

    assert command[index + 1] == "0"


def test_curl_https_only():

    command = curl_command()

    assert command[
        command.index("--proto") + 1
    ] == "=https"


@pytest.mark.parametrize("status", [
    301, 302, 303, 307, 308
])
def test_redirect_rejected(status):

    handler = NoRedirectHandler()

    with pytest.raises(ValueError):

        handler.redirect_request(
            None,
            None,
            status,
            "Redirect",
            {},
            "https://evil.com/file"
        )
