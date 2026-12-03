from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import preview_allowed
def test_final_design():
    h=Path(__file__).with_name("outdoor.html").read_text()
    for x in ('data-node-id="16:2"','data-node-id="16:193"','data-node-id="6:2"','data-node-id="16:317"','geometry_reference','intent=plan&activity=hiking','/figma-ui/hero-landscape.svg'):
        assert x in h
    assert "api/mcp/asset" not in h
    assert preview_allowed("GET","/figma-ui/hike.png")
    assert not preview_allowed("POST","/figma-ui/hike.png")
    c=TestClient(app,base_url="http://localhost")
    assert c.get("/figma-ui/hike.png").status_code==200
    assert c.get("/figma-ui/missing.png").status_code==404
