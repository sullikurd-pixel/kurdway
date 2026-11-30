import pytest
from places_catalogue import normalize, LIMIT

def node(i=1, kind="town", lat=36.2, lon=44.0):
    return {"type":"node","id":i,"lat":lat,"lon":lon,
            "tags":{"place":kind,"name":"Test","name:ckb":"شار","name:ku":"Bajar"}}

def test_names_and_deduplication():
    rows=normalize({"elements":[node(),node(),node(2,"village")]},"iq")
    assert len(rows)==2
    assert "شار" in rows[0][5] and "Bajar" in rows[0][5]

def test_bad_records():
    assert normalize({"elements":[node(1,"unknown"),node(2,lat=True),node(3,lon=181),node(4,lat=float("nan"))]},"ir")==[]

@pytest.mark.parametrize("payload",[{"remark":"timeout","elements":[]},{"elements":[None]*LIMIT},{}])
def test_incomplete(payload):
    with pytest.raises(ValueError):
        normalize(payload,"tr")

def test_invalid_region():
    with pytest.raises(ValueError):
        normalize({"elements":[node()]},"invalid")


def test_outside_region_rejected():
    assert normalize({"elements":[node(lat=0,lon=0)]},"iq")==[]

def test_file_import_rejects_empty_before_writing(tmp_path, monkeypatch):
    import places_catalogue as places
    source=tmp_path/"empty.json"
    source.write_text('{"elements":[]}')
    monkeypatch.setattr(places,"initialize",lambda: pytest.fail("must not write invalid import"))
    with pytest.raises(ValueError):
        places.import_file(source,"iq")


def test_download_bounds_before_network(monkeypatch):
    import places_catalogue as places
    monkeypatch.setattr(places,"urlopen",lambda *a,**k: pytest.fail("invalid bounds must not reach network"))
    for bounds in [(0,0,1,1),(35,43,36,44),(36,44,35,44.1)]:
        with pytest.raises(ValueError): places.download_area("iq",bounds)
