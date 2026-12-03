
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed
ROOT=Path(__file__).resolve().parent
def test_offline_route_shell():
    c=TestClient(app,base_url="http://localhost")
    for p in ("/offline-routes","/offline-routes.js","/offline-routes.css","/offline-routes-sw.js"):
        assert c.get(p).status_code==200
        assert preview_allowed("GET",p)
        assert not preview_allowed("POST",p)
    assert "connect-src 'none'" in c.get("/offline-routes").headers["content-security-policy"]
def test_route_storage_and_privacy():
    s=(ROOT/"offline-routes.js").read_text()
    assert "watchPosition" in s and "clearWatch" in s and "localStorage" in s
    assert "fetch(" not in s and "XMLHttpRequest" not in s
    assert "saveOfflineRoute" in (ROOT/"route-ui.js").read_text()
    assert "offline-routes.js" in (ROOT/"maps.html").read_text()
