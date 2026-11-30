"""Regression tests for the temporary public-data-only LAN preview."""
import json
from fastapi.testclient import TestClient
from mobile_preview import create_app

HOST = "192.168.1.10"
DATA = {"type": "FeatureCollection", "features": []}

def client():
    return TestClient(create_app(HOST, json.dumps(DATA).encode()),
                      base_url=f"http://{HOST}:8773")

def test_map_and_catalogue_available():
    with client() as c:
        page = c.get("/maps")
        assert page.status_code == 200
        assert 'id="mountainmap"' in page.text
        assert 'id="openEmergency"' in page.text
        assert page.headers["permissions-policy"] == "geolocation=()"
        assert c.get("/api/geography/peaks").json() == DATA
        for path in ("/maps.js", "/maps.css", "/brand-logo"):
            assert c.get(path).status_code == 200

def test_private_surfaces_not_exposed():
    with client() as c:
        for path in ("/admin", "/account", "/api/admin", "/api/account",
                     "/server.py", "/database.py", "/docs", "/openapi.json"):
            assert c.get(path).status_code == 404
        assert c.post("/api/geography/peaks", json={}).status_code == 405

def test_untrusted_host_rejected():
    with client() as c:
        assert c.get("/maps", headers={"Host": "evil.example"}).status_code == 400
