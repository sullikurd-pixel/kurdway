import secrets

import pytest

from atlas_geographic_cursor import (
    CursorSigner,
    CURSOR_TTL,
    MAX_TOKEN_LENGTH
)

from atlas_secure_geographic_service import (
    request_scope,
    secure_geographic_viewport
)

from test_atlas_geographic_service_v198d8a import (
    sources,
    BOUNDS
)

SNAPSHOT = "a" * 64


@pytest.fixture
def signer():

    return CursorSigner(secrets.token_bytes(32))


@pytest.fixture
def scope():

    return request_scope(
        SNAPSHOT, *BOUNDS,
        "ckb", "all", "all", 200
    )


def test_signed_cursor_roundtrip(signer, scope):

    token = signer.issue("123", scope, now=100)

    assert signer.verify(
        token, scope, now=101
    ) == "123"


def test_large_identity_precision(signer, scope):

    position = str(2**63 - 1)

    token = signer.issue(
        position, scope, now=100
    )

    assert signer.verify(
        token, scope, now=100
    ) == position


def test_signature_tampering(signer, scope):

    token = signer.issue("123", scope, now=100)

    first, second = token.split(".")

    replacement = "A" if second[0] != "A" else "B"

    changed = first + "." + replacement + second[1:]

    with pytest.raises(ValueError):

        signer.verify(changed, scope, now=101)


def test_payload_tampering(signer, scope):

    token = signer.issue("123", scope, now=100)

    replacement = "A" if token[0] != "A" else "B"

    with pytest.raises(ValueError):

        signer.verify(
            replacement + token[1:],
            scope,
            now=101
        )


def test_expired_cursor(signer, scope):

    token = signer.issue("123", scope, now=100)

    with pytest.raises(ValueError):

        signer.verify(
            token, scope,
            now=100 + CURSOR_TTL
        )


def test_last_valid_second(signer, scope):

    token = signer.issue("123", scope, now=100)

    assert signer.verify(
        token, scope,
        now=100 + CURSOR_TTL - 1
    ) == "123"


def test_future_cursor(signer, scope):

    token = signer.issue("123", scope, now=100)

    with pytest.raises(ValueError):

        signer.verify(token, scope, now=99)


@pytest.mark.parametrize("field,value", [
    ("snapshot", "b" * 64),
    ("locale", "kmr"),
    ("country", "iq"),
    ("category", "natural=peak"),
    ("limit", 100),
    ("bounds", [43.8, 35.9, 44.5, 36.5]),
    ("schema_version", 2),
    ("service", "different_service")
])
def test_scope_protection(
    signer, scope, field, value
):

    token = signer.issue("123", scope, now=100)

    changed = dict(scope)

    changed[field] = value

    with pytest.raises(ValueError):

        signer.verify(token, changed, now=101)


def test_different_secret(signer, scope):

    token = signer.issue("123", scope, now=100)

    other = CursorSigner(secrets.token_bytes(32))

    with pytest.raises(ValueError):

        other.verify(token, scope, now=101)


@pytest.mark.parametrize("secret", [
    None, "", b"", b"x" * 31, b"x" * 129
])
def test_invalid_secrets(secret):

    with pytest.raises(ValueError):

        CursorSigner(secret)


@pytest.mark.parametrize("token", [
    None, [], {}, 123, True, "",
    "123", ".", "a.b.c",
    "abc=.def", "abc.ø",
    "a" * (MAX_TOKEN_LENGTH + 1)
])
def test_invalid_tokens(signer, scope, token):

    with pytest.raises(ValueError):

        signer.verify(token, scope, now=100)


@pytest.mark.parametrize("position", [
    None, "0", "-1", "01", "1.2",
    str(2**63), 123
])
def test_invalid_positions(
    signer, scope, position
):

    with pytest.raises(ValueError):

        signer.issue(position, scope, now=100)


def test_secure_pagination(sources, signer):

    cursor = None
    identities = []

    for _ in range(10):

        result = secure_geographic_viewport(
            *sources,
            signer,
            SNAPSHOT,
            *BOUNDS,
            locale="ckb",
            cursor=cursor,
            limit=1
        )

        identities.extend(
            row["id"]
            for row in result["features"]
        )

        assert result["cursor_authenticated"]

        assert not result[
            "public_release_approved"
        ]

        cursor = result["next_cursor"]

        if cursor is None:
            break

        assert "." in cursor

    else:

        pytest.fail("Pagination did not finish")

    assert set(identities) == {
        "n1", "n2", "n4"
    }

    assert len(identities) == 3


def test_changed_language_rejected(
    sources, signer
):

    first = secure_geographic_viewport(
        *sources,
        signer,
        SNAPSHOT,
        *BOUNDS,
        locale="ckb",
        limit=1
    )

    assert first["next_cursor"]

    with pytest.raises(ValueError):

        secure_geographic_viewport(
            *sources,
            signer,
            SNAPSHOT,
            *BOUNDS,
            locale="kmr",
            limit=1,
            cursor=first["next_cursor"]
        )


def test_write_mode_rejected(sources, signer):

    sources[0].execute("PRAGMA query_only=OFF")

    with pytest.raises(ValueError):

        secure_geographic_viewport(
            *sources,
            signer,
            SNAPSHOT,
            *BOUNDS
        )
