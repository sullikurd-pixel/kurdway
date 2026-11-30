from pathlib import Path
ROOT=Path(__file__).resolve().parent

def test_places_use_shared_directions():
    script=(ROOT/"route-ui.js").read_text()
    assert "endpointSet('To',{lon:c[0],lat:c[1]}" in script
    assert "el('gpsFrom').click()" in script
    assert "window.kurdwaySettlementSearch?.()" in script
    assert "window.kurdwaySettlementSearch=()=>records.slice()" in (ROOT/"places-ui.js").read_text()
