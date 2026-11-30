from pathlib import Path
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parent

class IDs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
    def handle_starttag(self,tag,attrs):
        self.ids.extend(v for k,v in attrs if k=="id")

def test_gpx_controls():
    parser=IDs()
    parser.feed((ROOT/"maps.html").read_text())
    for name in ("importGPX","routeElevation","exportRoute"):
        assert parser.ids.count(name)==1

def test_local_gpx_wiring():
    script=(ROOT/"route-ui.js").read_text()
    section=script.split("function parseTrack",1)[1]
    assert "file.text()" in section
    assert "fetch(" not in section
    assert "50000" in section
    assert "DOCTYPE" in section
    assert "data.complete" in section
    assert "heights" in script.split("el('exportRoute').onclick",1)[1]
