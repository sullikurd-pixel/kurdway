import pytest

from atlas_data_sources import (
    source_url,
    curl_command,
    parse_checksum
)

from atlas_network_security import (
    validate_source_url
)

EXPECTED_PATHS = {
    "ir": "asia/iran/iran",
    "iq": "asia/iraq/iraq",
    "tr": "europe/turkey/turkey",
    "sy": "asia/syria/syria"
}


@pytest.mark.parametrize(
    "region", sorted(EXPECTED_PATHS)
)
def test_canonical_provider_url(region):

    expected = (
        "https://download.geofabrik.de/"
        + EXPECTED_PATHS[region]
        + "-latest.osm.pbf"
    )

    assert source_url(region) == expected


@pytest.mark.parametrize(
    "region", sorted(EXPECTED_PATHS)
)
def test_checksum_source_url(region):

    url = source_url(region) + ".md5"

    assert validate_source_url(
        url, "download.geofabrik.de"
    ) == url


def test_redirect_policy_preserved():

    command = curl_command()

    assert "--location" not in command

    assert command[
        command.index("--max-redirs") + 1
    ] == "0"


def test_local_curl_configuration_disabled():

    assert curl_command()[1] == "--disable"


def test_https_policy_preserved():

    command = curl_command()

    assert command[
        command.index("--proto") + 1
    ] == "=https"


def test_redirect_html_not_accepted_as_checksum():

    with pytest.raises(ValueError):

        parse_checksum(
            "<html>301 Moved Permanently</html>"
        )


@pytest.mark.parametrize("region", [
    "../iran",
    "https://evil.example",
    "unknown",
    ""
])
def test_unapproved_region_rejected(region):

    with pytest.raises(ValueError):

        source_url(region)
