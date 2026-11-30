"""Static integration checks; device GPS and clock behavior require browser tests."""
from pathlib import Path
from html.parser import HTMLParser
ROOT = Path(__file__).resolve().parent

class IDs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
    def handle_starttag(self, tag, attrs):
        self.ids.extend(v for k, v in attrs if k == "id")

def test_trip_controls_exist():
    p = IDs()
    p.feed((ROOT / "maps.html").read_text())
    for name in ("gpsStart", "gpsPause", "gpsResume", "gpsReturn", "gpsStop", "gpsClear", "gpsExport", "tripTime"):
        assert p.ids.count(name) == 1

def test_trip_controls_wired():
    js = (ROOT / "maps.js").read_text()
    for button, action in (("gpsPause", "pauseGPS"), ("gpsResume", "resumeGPS"), ("gpsReturn", "startReturn"), ("gpsStop", "stopGPS")):
        assert f"by('{button}').onclick={action}" in js

def test_private_segmented_track():
    js = (ROOT / "maps.js").read_text()
    section = js.split("// Private trip clock:", 1)[1].split("const status=t=>", 1)[0]
    assert "fetch(" not in section
    assert "localStorage" not in section
    assert "clearWatch" in section
    assert "segment:p.segment" in section
    assert "paused_ms" in section
    assert "document.hidden" in section
    assert "performance.now()" in section
