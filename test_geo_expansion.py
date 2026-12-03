
import sqlite3,json
from KURDWAY_GEODATA_EXPANSION_BUILD import ingest,clean
def test_expansion_import(tmp_path):
    p=tmp_path/"test.jsonl"
    row=["attractions","iq","node",123,"spring",{"type":"Point","coordinates":[44,36]},{"name":"Test","email":"private@example.com"}]
    p.write_text(json.dumps({"format":"kurdway-osm-expansion-v1"})+"\n"+json.dumps(row)+"\n")
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE users(email)")
    assert ingest(db,p)==1
    assert ingest(db,p)==1
    assert db.execute("SELECT count(*) FROM public_geo_expansion").fetchone()[0]==1
    assert "private@example.com" not in db.execute("SELECT tags FROM public_geo_expansion").fetchone()[0]
def test_restricted_and_invalid():
    import pytest
    with pytest.raises(ValueError):clean("iq","node",1,"spring",{"type":"Point","coordinates":[44,36]},{"access":"private"})
    with pytest.raises(ValueError):clean("iq","node",1,"spring",{"type":"Point","coordinates":[444,36]}, {})
