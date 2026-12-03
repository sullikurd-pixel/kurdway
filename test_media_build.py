
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed
ROOT=Path(__file__).resolve().parent
def test_private_media_shell():
    c=TestClient(app,base_url="http://localhost")
    for p in ("/media-studio","/media-studio.js","/media-studio.css"):
        assert c.get(p).status_code==200
        assert preview_allowed("GET",p)
        assert not preview_allowed("POST",p)
    assert c.get("/media-studio").headers["content-security-policy"].find("connect-src 'none'")>=0
def test_media_no_upload():
    s=(ROOT/"media-studio.js").read_text()
    assert "MediaRecorder" in s and "captureStream" in s
    assert "fetch(" not in s and "XMLHttpRequest" not in s
    assert "revokeObjectURL" in s
    assert "navigator.share" in s
