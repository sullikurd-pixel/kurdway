"""Explicit geographic network trust policy."""

from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler

APPROVED_HOSTS = frozenset({
    "download.geofabrik.de",
    "overpass-api.de"
})


def validate_source_url(url, expected_host):

    if expected_host not in APPROVED_HOSTS:
        raise ValueError("Unapproved source host")

    if not isinstance(url, str):
        raise ValueError("Invalid URL type")

    if not url or len(url) > 4096:
        raise ValueError("Invalid URL length")

    if any(
        ord(char) < 33
        or ord(char) == 127
        or char == "\\"
        for char in url
    ):
        raise ValueError("Invalid URL characters")

    parsed = urlsplit(url)

    if parsed.scheme != "https":
        raise ValueError("HTTPS required")

    if parsed.hostname != expected_host:
        raise ValueError("Unapproved destination")

    if parsed.username is not None:
        raise ValueError("URL credentials prohibited")

    if parsed.password is not None:
        raise ValueError("URL credentials prohibited")

    if parsed.port not in (None, 443):
        raise ValueError("Unapproved network port")

    if parsed.fragment:
        raise ValueError("URL fragments prohibited")

    if parsed.netloc.lower() not in {
        expected_host,
        expected_host + ":443"
    }:
        raise ValueError("Invalid authority")

    return url


class NoRedirectHandler(HTTPRedirectHandler):

    def redirect_request(
        self, req, fp, code,
        msg, headers, newurl
    ):

        raise ValueError(
            "Geographic source redirect blocked"
        )


class InspectRedirectHandler(HTTPRedirectHandler):

    def redirect_request(
        self, req, fp, code,
        msg, headers, newurl
    ):

        return None
