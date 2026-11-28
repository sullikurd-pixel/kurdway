from geography import normalize
import pytest

def peak(i=1,lat=36.7,lon=44.8):
    return {"type":"node","id":i,"lat":lat,"lon":lon,
            "tags":{"natural":"peak","name":"Test peak","name:ckb":"چیا","ele":"3000"}}

def test_normalize():
    rows=normalize({"elements":[peak(),peak(),peak(2,0,0)]},"iq")
    assert len(rows)==1
    assert rows[0][:4]==("iq",1,36.7,44.8)
    assert "چیا" in rows[0][4]

def test_reject_incomplete():
    with pytest.raises(ValueError):
        normalize({"elements":[peak()],"remark":"timeout"},"iq")

def test_invalid_coordinates():
    assert normalize({"elements":[peak(1,float("nan"),44.8),peak(2,True,44.8)]},"iq")==[]
