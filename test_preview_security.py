"""Permanent KurdWay preview access protection tests."""

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from platform_preview import ReadOnlyPreview, preview_allowed


@pytest.fixture
def client():

    app = FastAPI()

    @app.api_route(
        "/{path:path}",
        methods=["GET", "HEAD", "POST", "PUT",
                 "PATCH", "DELETE", "OPTIONS"]
    )
    async def endpoint(path: str):
        return {"reached_backend": True}

    return TestClient(ReadOnlyPreview(app))


@pytest.mark.parametrize("path", [
    "/",
    "/maps",
    "/maps.html",
    "/api/health",
    "/elevation-navigation.js"
])
def test_allowed_read_paths(client, path):

    response = client.get(path)

    assert response.status_code == 200

    assert response.headers.get(
        "x-robots-tag"
    ) == "noindex, nofollow"


@pytest.mark.parametrize("path", [
    "/admin",
    "/admin.html",
    "/api/admin",
    "/api/account",
    "/api/accounts",
    "/api/users",
    "/api/auth",
    "/api/messages",
    "/api/profile",
    "/api/private",
    "/.env",
    "/.git/config",
    "/governance/constitution.json"
])
def test_sensitive_paths_blocked(client, path):

    response = client.get(path)

    assert response.status_code == 403
    assert "reached_backend" not in response.text
    assert response.headers.get(
        "cache-control"
    ) == "no-store"


@pytest.mark.parametrize("method", [
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "OPTIONS"
])
def test_write_operations_blocked(client, method):

    response = client.request(
        method,
        "/api/health"
    )

    assert response.status_code == 403
    assert "reached_backend" not in response.text


def test_unknown_path_blocked(client):

    response = client.get(
        "/unknown-private-endpoint"
    )

    assert response.status_code == 403


def test_route_exception_not_general_permission():

    assert not preview_allowed(
        "POST", "/api/routes/plan"
    )

    assert not preview_allowed(
        "POST", "/api/routes/save"
    )


def test_head_read_permission():

    assert preview_allowed(
        "HEAD", "/api/health"
    )


def test_websocket_blocked(client):

    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc:

        with client.websocket_connect(
            "/api/messages"
        ):
            pytest.fail(
                "Unexpected WebSocket access"
            )

    assert exc.value.code == 1008


def test_codespace_preview_only_binds_loopback(monkeypatch):
    import platform_preview as preview

    settings = {}
    monkeypatch.setenv("CODESPACE_NAME", "test-preview")
    monkeypatch.setenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")
    monkeypatch.setattr(preview, "app", FastAPI())
    monkeypatch.setattr(preview.uvicorn, "run", lambda app, **kwargs: settings.update(kwargs))
    preview.main()
    assert settings == {"host": "127.0.0.1", "port": 8782, "proxy_headers": False, "access_log": False}
