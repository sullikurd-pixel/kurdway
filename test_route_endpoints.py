from pathlib import Path
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parent

class IDs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
    def handle_starttag(self, tag, attrs):
        self.ids.extend(v for k,v in attrs if k=="id")

def test_endpoint_controls():
    parser=IDs()
    parser.feed((ROOT/"maps.html").read_text())
    for name in ("routeFrom","routeTo","findFrom","findTo","gpsFrom","mapFrom","mapTo","swapEndpoints","buildEndpoints","endpointStatus","fromResults","toResults"):
        assert parser.ids.count(name)==1

def test_local_endpoint_wiring():
    script=(ROOT/"route-ui.js").read_text()
    assert "points=[a,b]" in script
    assert "el('calculateRoute').click()" in script
    assert "endpointDraft.From" in script
    assert "fetch('/api/routes/plan'" in script


def test_automatic_route_selection_wiring():
    script=(ROOT/"route-ui.js").read_text()
    assert "autoEndpoints();" in script
    assert "setTimeout(()=>buildEndpoints(true),180)" in script
    assert "el('quickAB').onclick" in script
    assert "Tap destination B" in script


def test_simple_directions_layout():
    html=(ROOT/"maps.html").read_text()
    directions=html.split('id="simpleDirections"',1)[1].split('</section>',1)[0]
    for name in ("routeFrom","routeTo","routeActivity","routeStatus","quickAB","cancelPick"):
        assert 'id="'+name+'"' in directions
    assert 'id="buildEndpoints" hidden' in directions
