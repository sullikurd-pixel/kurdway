"""Static wiring checks; browser rendering requires separate verification."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def test_vector_outdoor():
    js = (ROOT / "maps.js").read_text()
    html = (ROOT / "maps.html").read_text()
    assert "maplibre-contour@0.1.0" in html
    assert "by('flat').onclick=showTopo" in js
    assert "type:'vector',tiles:[contourDem.contourProtocolUrl" in js
    assert "tile.opentopomap.org" not in js
    assert "kw-contour-lines" in js
    assert "kw-contour-labels" in js

def test_other_modes_preserved():
    js = (ROOT / "maps.js").read_text()
    assert "by('terrain').onclick=()=>{try{hideTopo();" in js
    assert "by('relief').onclick=()=>{hideTopo();" in js
    assert "kw-track-line" in js
    assert "function topoFailure()" in js
