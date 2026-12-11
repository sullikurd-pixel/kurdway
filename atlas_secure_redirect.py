"""Controlled Geofabrik metadata redirects.

Each destination is validated before a request.
No unrestricted redirects or production writes.
"""

import re

from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener
from urllib.error import HTTPError

from atlas_network_security import (
    validate_source_url,
    InspectRedirectHandler
)

HOST = "download.geofabrik.de"
MAX_REDIRECTS = 5

REDIRECT_CODES = frozenset({
    301, 302, 303, 307, 308
})


def validated_destination(url, original):

    validate_source_url(url, HOST)
    validate_source_url(original, HOST)

    target = urlsplit(url)
    initial = urlsplit(original)

    if target.query or target.fragment:

        raise ValueError(
            "Unexpected provider URL parameters"
        )

    if not initial.path.endswith(
        "-latest.osm.pbf"
    ):

        raise ValueError(
            "Invalid original extract URL"
        )

    prefix = initial.path[
        :-len("-latest.osm.pbf")
    ]

    pattern = (
        re.escape(prefix)
        + r"-(?:latest|[0-9]{6}|[0-9]{8})"
        + r"\.osm\.pbf"
    )

    if not re.fullmatch(
        pattern, target.path
    ):

        raise ValueError(
            "Unexpected geographic extract destination"
        )

    return url


def head_request(url):

    validate_source_url(url, HOST)

    opener = build_opener(
        InspectRedirectHandler()
    )

    request = Request(
        url,
        method="HEAD",
        headers={
            "User-Agent": "KurdWay-Geodata/19.8",
            "Accept-Encoding": "identity"
        }
    )

    try:

        with opener.open(
            request,
            timeout=30
        ) as response:

            return (
                response.status,
                response.headers
            )

    except HTTPError as exc:

        try:

            return exc.code, exc.headers

        finally:

            exc.close()


def resolve_extract(
    original,
    transport=None
):

    if transport is None:
        transport = head_request

    url = validated_destination(
        original, original
    )

    visited = set()
    chain = []

    for step in range(MAX_REDIRECTS + 1):

        validated_destination(
            url, original
        )

        if url in visited:

            raise RuntimeError(
                "Provider redirect loop"
            )

        visited.add(url)

        status, headers = transport(url)

        chain.append({
            "url": url,
            "status": status
        })

        if status == 200:

            lengths = headers.get_all(
                "Content-Length", []
            )

            if (
                len(lengths) != 1
                or not re.fullmatch(
                    r"[0-9]{1,12}",
                    lengths[0].strip()
                )
            ):

                raise RuntimeError(
                    "Invalid provider file size"
                )

            return {
                "url": url,
                "bytes": int(lengths[0]),
                "redirect_chain": chain
            }

        if status not in REDIRECT_CODES:

            raise RuntimeError(
                f"Unexpected HTTP status {status}"
            )

        if step >= MAX_REDIRECTS:

            raise RuntimeError(
                "Provider redirect limit"
            )

        locations = headers.get_all(
            "Location", []
        )

        if len(locations) != 1:

            raise RuntimeError(
                "Invalid redirect destination"
            )

        location = locations[0]

        if (
            not location
            or any(
                ord(c) < 33
                or ord(c) == 127
                or c == "\\"
                for c in location
            )
        ):

            raise ValueError(
                "Invalid redirect characters"
            )

        url = validated_destination(
            urljoin(url, location),
            original
        )

    raise RuntimeError(
        "Provider resolution incomplete"
    )
