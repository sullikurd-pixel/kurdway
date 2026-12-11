"""Static integration checks; real browser storage tests remain mandatory."""
from pathlib import Path
import re
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parent

class IDs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                self.ids.append(value)

def test_offline_controls_exist_once():
    parser = IDs()
    parser.feed((ROOT / "maps.html").read_text())
    for name in ("saveCatalogue", "deleteCatalogue", "catalogueStatus"):
        assert parser.ids.count(name) == 1

def test_catalogue_separate_from_shell():
    script = (ROOT / "maps.js").read_text()
    worker = (ROOT / "maps-sw.js").read_text()
    assert "kurdway-public-catalogue-v1" in script
    cache = re.search(
        r"const CACHE=['\"]kurdway-map-shell-v([1-9][0-9]*)['\"]",
        worker
    )
    assert cache is not None, "Invalid map shell cache version"
    assert "kurdway-public-catalogue" not in worker
    assert "credentials:'omit'" in worker
    assert "url.origin!==self.location.origin" in worker
    assert "!SHELL.includes(url.pathname)" in worker
    assert "req.method!=='GET'" in worker
    assert "/api/geography/peaks" not in worker
    assert "startsWith('kurdway-map-shell-')" in worker

def test_explicit_save_delete_wiring():
    script = (ROOT / "maps.js").read_text()
    assert "by('saveCatalogue').onclick=()=>loadCatalogue(true)" in script
    assert "await caches.delete(CATALOGUE_CACHE)" in script
    assert "credentials:'omit'" in script
    assert "No offline map tiles." in script
