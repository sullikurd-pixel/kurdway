import secrets
import sqlite3

import pytest

from fastapi.testclient import TestClient

from atlas_private_http import (
    create_private_app,
    file_digest,
    read_only_database
)

from test_atlas_geographic_service_v198d8a import sources


PARAMS = {
    "west": "43.9",
    "south": "35.9",
    "east": "44.5",
    "north": "36.5",
    "zoom": "12",
    "locale": "ckb"
}

ENDPOINT = "/api/private/atlas/viewport"


def local_transport(app, address="127.0.0.1"):

    async def transport(scope, receive, send):

        scope = dict(scope)

        if scope["type"] == "http":

            scope["client"] = (address, 12345)

        await app(scope, receive, send)

    return transport


@pytest.fixture
def setup(sources, tmp_path):

    paths = []

    for index, original in enumerate(sources[:2]):

        path = tmp_path / f"source-{index}.sqlite3"

        with sqlite3.connect(path) as target:

            original.backup(target)

        target.close()

        paths.append(path)

    secret = secrets.token_urlsafe(32)

    app = create_private_app(
        paths[0],
        file_digest(paths[0]),
        paths[1],
        file_digest(paths[1]),
        secret
    )

    return app, secret, paths


@pytest.fixture
def client(setup):

    app, secret, _ = setup

    with TestClient(
        local_transport(app),
        base_url="http://localhost"
    ) as client:

        client.headers[
            "x-kurdway-private-token"
        ] = secret

        yield client


def test_valid_request(client):

    result = client.get(
        ENDPOINT,
        params=PARAMS
    )

    assert result.status_code == 200

    data = result.json()

    assert data["type"] == "FeatureCollection"

    assert data["private_preview"]

    assert data["locale"] == "ckb"

    assert data["direction"] == "rtl"

    assert {
        item["id"]
        for item in data["features"]
    } == {"n1", "n2"}

    assert not data["public_release_approved"]


def test_no_cache(client):

    result = client.get(
        ENDPOINT, params=PARAMS
    )

    assert "no-store" in result.headers[
        "cache-control"
    ]

    assert result.headers[
        "x-content-type-options"
    ] == "nosniff"


def test_missing_token(setup):

    app, _, _ = setup

    with TestClient(
        local_transport(app),
        base_url="http://localhost"
    ) as client:

        assert client.get(
            ENDPOINT, params=PARAMS
        ).status_code == 403


def test_wrong_token(client):

    result = client.get(
        ENDPOINT,
        params=PARAMS,
        headers={
            "x-kurdway-private-token": "incorrect"
        }
    )

    assert result.status_code == 403


def test_remote_peer_rejected(setup):

    app, secret, _ = setup

    with TestClient(
        local_transport(app, "192.0.2.1"),
        base_url="http://localhost"
    ) as client:

        result = client.get(
            ENDPOINT,
            params=PARAMS,
            headers={
                "x-kurdway-private-token": secret
            }
        )

        assert result.status_code == 403


def test_untrusted_host(client):

    result = client.get(
        ENDPOINT,
        params=PARAMS,
        headers={"host": "untrusted.example"}
    )

    assert result.status_code == 400


@pytest.mark.parametrize("header", [
    "forwarded",
    "x-forwarded-for",
    "x-forwarded-host",
    "x-forwarded-proto",
    "x-real-ip"
])
def test_proxy_rejected(client, header):

    result = client.get(
        ENDPOINT,
        params=PARAMS,
        headers={header: "127.0.0.1"}
    )

    assert result.status_code == 403


@pytest.mark.parametrize("field,value", [
    ("west", "NaN"),
    ("east", "Infinity"),
    ("west", "181"),
    ("north", "91"),
    ("zoom", "99"),
    ("limit", "201"),
    ("limit", "0"),
    ("locale", "unknown"),
    ("category", "unknown"),
    ("country", "unknown"),
    ("cursor", "invalid"),
    ("unknown", "value")
])
def test_invalid_parameters(client, field, value):

    params = {
        **PARAMS,
        field: value
    }

    result = client.get(
        ENDPOINT,
        params=params
    )

    assert result.status_code == 400

    assert result.json()[
        "error"
    ] == "invalid_map_request"


def test_duplicate_parameters(client):

    params = list(PARAMS.items())

    params.append(("zoom", "14"))

    assert client.get(
        ENDPOINT,
        params=params
    ).status_code == 400


def test_missing_bounds(client):

    assert client.get(
        ENDPOINT
    ).status_code == 400


def test_oversized_request(client):

    assert client.get(
        ENDPOINT + "?cursor=" + "a" * 5000
    ).status_code == 400


def test_legacy_kurmanji(client):

    result = client.get(
        ENDPOINT,
        params={
            **PARAMS,
            "locale": "ku"
        }
    )

    assert result.status_code == 200

    assert result.json()["locale"] == "kmr"


def test_deferred_zoom(client):

    result = client.get(
        ENDPOINT,
        params={
            **PARAMS,
            "zoom": "7"
        }
    )

    assert result.status_code == 200

    assert result.json()["deferred"]

    assert not result.json()["features"]


def test_complete_http_pagination(client):

    params = {
        **PARAMS,
        "limit": "1"
    }

    identities = []

    for _ in range(10):

        result = client.get(
            ENDPOINT,
            params=params
        )

        assert result.status_code == 200

        data = result.json()

        identities.extend(
            item["id"]
            for item in data["features"]
        )

        if data["next_cursor"] is None:
            break

        params["cursor"] = data["next_cursor"]

    else:

        pytest.fail("Pagination did not finish")

    assert set(identities) == {"n1", "n2"}

    assert len(identities) == 2


def test_changed_cursor_scope(client):

    params = {
        **PARAMS,
        "limit": "1"
    }

    first = client.get(
        ENDPOINT, params=params
    ).json()

    assert first["next_cursor"]

    result = client.get(
        ENDPOINT,
        params={
            **params,
            "locale": "kmr",
            "cursor": first["next_cursor"]
        }
    )

    assert result.status_code == 400


def test_database_read_only(setup):

    _, _, paths = setup

    db = read_only_database(paths[0])

    try:

        with pytest.raises(sqlite3.OperationalError):

            db.execute(
                "CREATE TABLE prohibited(id INTEGER)"
            )

        db.execute("PRAGMA query_only=OFF")

        with pytest.raises(sqlite3.OperationalError):

            db.execute(
                "CREATE TABLE prohibited(id INTEGER)"
            )

    finally:

        db.close()


def test_database_hash_mismatch(setup):

    _, secret, paths = setup

    with pytest.raises(ValueError):

        create_private_app(
            paths[0],
            "0" * 64,
            paths[1],
            file_digest(paths[1]),
            secret
        )


@pytest.mark.parametrize("path", [
    "/docs", "/redoc", "/openapi.json"
])
def test_private_documentation_disabled(client, path):

    assert client.get(path).status_code == 404


def test_post_not_supported(client):

    assert client.post(
        ENDPOINT,
        params=PARAMS
    ).status_code == 405


def test_preview_boundary(tmp_path, monkeypatch):
    """Use a stub transport so CI needs neither local map assets nor private data."""
    import atlas_preview
    from starlette.responses import Response

    seen = []

    async def gateway(scope, receive, send):
        seen.append(dict(scope["headers"]))
        await Response(status_code=204)(scope, receive, send)

    monkeypatch.setattr(atlas_preview, "LIBS", {})
    monkeypatch.setattr(atlas_preview, "create_private_app", lambda *args: gateway)
    session = secrets.token_urlsafe(32)
    app = atlas_preview.preview(tmp_path, "127.0.0.1", session.encode())
    browser = TestClient(local_transport(app), base_url="http://127.0.0.1")
    auth = {"x-preview-session": session}
    view = atlas_preview.VIEW
    assert browser.get(view).status_code == 403
    for key in ("host", "forwarded", "x-forwarded-for", "x-real-ip", "x-kurdway-private-token"):
        assert browser.get(view, headers={**auth, key: "untrusted"}).status_code == 403
    assert browser.get(view, headers=list(auth.items()) * 2).status_code == 403
    assert browser.get("/api/admin/overview", headers=auth).status_code == 404
    assert browser.post(view, headers=auth).status_code == 403
    assert not seen
    assert browser.get(view, headers=auth).status_code == 204
    assert b"x-preview-session" not in seen[0]
    token = seen[0][b"x-kurdway-private-token"]
    for path in ("/maps", "/atlas-map-view.mjs", "/atlas-map-loader.mjs"):
        response = browser.get(path, headers=auth)
        assert response.status_code == 200
        assert session.encode() not in response.content
        assert token not in response.content


def test_preview_relay_does_not_forward_or_log_authentication(capsys):
    import asyncio
    import httpx
    from atlas_preview import relay, ROUTE, VIEW

    origin = "http://127.0.0.1:4567"
    session = secrets.token_urlsafe(32)
    calls = []

    async def endpoint(request):
        calls.append(request)
        assert request.headers["x-preview-session"] == session
        assert "cookie" not in request.headers and "authorization" not in request.headers
        if len(calls) == 1:
            return httpx.Response(302, headers={"location": "https://example.invalid/"})
        if len(calls) == 2:
            raise httpx.ReadError("session " + session)
        return httpx.Response(200, headers={"x-preview-session": session, "cache-control": "no-store"},
                              content=b"ok")

    async def exercise():
        async with httpx.MockTransport(endpoint) as transport:
            async def send(url, method="GET", headers=None):
                return await relay(transport, origin, session, method, url, headers or {}, b"")

            for url in ("http://127.0.0.1:5555/maps", "https://example.invalid/", origin + "@example.invalid/"):
                assert (await send(url))[0] == 403
            assert (await send(origin + ROUTE, "POST", {"origin": "https://example.invalid"}))[0] == 403
            assert not calls
            assert (await send(origin + VIEW))[0] == 502
            assert (await send(origin + VIEW))[0] == 503
            status, headers, data = await send(origin + ROUTE, "POST", {
                "origin": origin, "cookie": "private", "authorization": "private"
            })
            assert (status, headers, data) == (200, {"cache-control": "no-store"}, b"ok")
            assert len(calls) == 3

    asyncio.run(exercise())
    output = capsys.readouterr()
    assert session not in output.out + output.err
