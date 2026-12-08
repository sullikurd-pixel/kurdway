from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed,ReadOnlyPreview
def test_performance_assets():
    c=TestClient(app,base_url="http://localhost")
    h=c.get("/").text
    assert 'name="robots" content="noindex,nofollow"' in h
    assert 'fetchpriority="high"' in h and "Qendil mountains, Kurdistan" in h
    assert "Disallow: /" in c.get("/robots.txt").text
    for name in ("qendil","bakur","basur","rojhilat","rojava"):
        for size in (480,960):
            url=f"/outdoor-image/{name}-{size}.webp"
            assert preview_allowed("GET",url) and not preview_allowed("POST",url)
            r=c.get(url)
            assert r.status_code==200 and r.headers["content-type"]=="image/webp"
            assert r.content[:4]==b"RIFF" and r.content[8:12]==b"WEBP"
    assert c.get("/outdoor-image/unknown.webp").status_code==404
    assert c.get("/outdoor-photo/tr").status_code==200
    pc=TestClient(ReadOnlyPreview(app),base_url="http://localhost")
    assert pc.get("/").headers["x-robots-tag"]=="noindex, nofollow"
