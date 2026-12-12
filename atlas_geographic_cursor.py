"""Authenticated pagination for private geographic services."""

import base64
import binascii
import hashlib
import hmac
import json
import re
import time

from atlas_geographic_service import parse_cursor

CURSOR_TTL = 900

MAX_TOKEN_LENGTH = 1024

TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

SHA_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def canonical_json(data):

    return json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False
    ).encode("utf-8")


def encode64(data):

    return base64.urlsafe_b64encode(
        data
    ).rstrip(b"=").decode("ascii")


def decode64(value):

    if not isinstance(value, str):

        raise ValueError("Invalid cursor encoding")

    if not TOKEN_PATTERN.fullmatch(value):

        raise ValueError("Invalid cursor encoding")

    try:

        decoded = base64.b64decode(
            value + "=" * (-len(value) % 4),
            altchars=b"-_",
            validate=True
        )

    except (ValueError, binascii.Error):

        raise ValueError(
            "Invalid cursor encoding"
        ) from None

    if encode64(decoded) != value:

        raise ValueError("Noncanonical cursor encoding")

    return decoded


def scope_fingerprint(scope):

    return hashlib.sha256(
        canonical_json(scope)
    ).hexdigest()


class CursorSigner:

    def __init__(self, secret):

        if (
            not isinstance(secret, bytes)
            or not 32 <= len(secret) <= 128
        ):

            raise ValueError(
                "Invalid cursor signing key"
            )

        self._secret = secret

    def signature(self, payload):

        return hmac.digest(
            self._secret,
            b"kurdway:geographic-cursor:v1:" + payload,
            "sha256"
        )

    def issue(self, cursor, scope, now=None):

        position = parse_cursor(cursor)

        if position <= 0:

            raise ValueError("Invalid cursor position")

        timestamp = int(time.time()) if now is None else now

        if type(timestamp) is not int or timestamp < 0:

            raise ValueError("Invalid clock")

        payload = canonical_json({
            "v": 1,
            "position": str(position),
            "scope": scope_fingerprint(scope),
            "iat": timestamp,
            "exp": timestamp + CURSOR_TTL
        })

        token = (
            encode64(payload)
            + "."
            + encode64(self.signature(payload))
        )

        if len(token) > MAX_TOKEN_LENGTH:

            raise ValueError("Cursor too large")

        return token

    def verify(self, token, scope, now=None):

        if (
            not isinstance(token, str)
            or not 1 <= len(token) <= MAX_TOKEN_LENGTH
            or token.count(".") != 1
        ):

            raise ValueError("Invalid cursor")

        encoded, signature = token.split(".", 1)

        payload = decode64(encoded)

        received = decode64(signature)

        expected = self.signature(payload)

        if not hmac.compare_digest(received, expected):

            raise ValueError("Invalid cursor signature")

        try:

            data = json.loads(payload)

        except (ValueError, UnicodeError):

            raise ValueError(
                "Invalid cursor payload"
            ) from None

        if not isinstance(data, dict):

            raise ValueError("Invalid cursor payload")

        if set(data) != {
            "v", "position", "scope", "iat", "exp"
        }:

            raise ValueError("Invalid cursor schema")

        if type(data["v"]) is not int or data["v"] != 1:

            raise ValueError("Invalid cursor version")

        if canonical_json(data) != payload:

            raise ValueError("Noncanonical cursor payload")

        timestamp = int(time.time()) if now is None else now

        if type(timestamp) is not int or timestamp < 0:

            raise ValueError("Invalid clock")

        if (
            type(data["iat"]) is not int
            or type(data["exp"]) is not int
            or data["iat"] < 0
            or data["exp"] - data["iat"] != CURSOR_TTL
            or not data["iat"] <= timestamp < data["exp"]
        ):

            raise ValueError("Expired or invalid cursor")

        if (
            not isinstance(data["scope"], str)
            or not SHA_PATTERN.fullmatch(data["scope"])
        ):

            raise ValueError("Invalid cursor scope")

        if not hmac.compare_digest(
            data["scope"],
            scope_fingerprint(scope)
        ):

            raise ValueError("Cursor scope mismatch")

        position = parse_cursor(data["position"])

        if position <= 0:

            raise ValueError("Invalid cursor position")

        return str(position)
