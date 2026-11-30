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
