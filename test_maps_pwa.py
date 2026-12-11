import json
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from mobile_preview import create_app

ROOT = Path(__file__).resolve().parent

def test_manifest_and_shell_assets():
    c = TestClient(app, base_url="http://localhost")
    try:
        response = c.get("/maps.webmanifest")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/manifest+json")
        data = response.json()
        assert data["start_url"] == data["scope"] == "/maps"
        for path in ("/maps", "/maps.js", "/maps.css", "/maps-ui.js", "/places-ui.js", "/route-ui.js", "/maps-sw.js", "/favicon.svg"):
            assert c.get(path).status_code == 200
        assert 'href="/maps.webmanifest"' in c.get("/maps").text
    finally:
        c.close()

def test_public_shell_scope_and_private_exclusions():
    worker = (ROOT / "maps-sw.js").read_text()
    shell = worker.split("const SHELL=", 1)[1].split(";", 1)[0]
    paths = json.loads(shell.replace("'", '"'))
    assert set(paths) == {
        "/maps", "/maps.css", "/maps.js",
        "/maps-ui.js", "/places-ui.js", "/route-ui.js",
        "/maps.webmanifest", "/favicon.svg",
        "/smart-navigation.js", "/live-navigation.js",
        "/navigation-eta.js", "/elevation-navigation.js"
    }
    assert not any(p.startswith("/api/") for p in paths)
    assert "credentials:'omit'" in worker
    assert "req.method!=='GET'" in worker
    assert "url.origin!==self.location.origin" in worker

def test_lan_preview_does_not_serve_worker():
    host = "192.168.1.10"
    with TestClient(create_app(host, b'{"type":"FeatureCollection","features":[]}'), base_url=f"http://{host}") as c:
        assert c.get("/maps-sw.js").status_code == 404
        assert c.get("/maps-ui.js").status_code == 200
        assert c.get("/maps").headers["permissions-policy"] == "geolocation=()"
