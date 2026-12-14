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


def test_gateway_retry(monkeypatch):
    import geography
    from urllib.error import HTTPError
    calls, delays = [], []
    def mock(region):
        calls.append(region)
        if len(calls) == 1:
            raise HTTPError("https://example.com", 502, "gateway", {}, None)
        return {"elements":[peak()]}
    monkeypatch.setattr(geography, "download_once", mock)
    monkeypatch.setattr(geography.time, "sleep", delays.append)
    assert geography.download("iq")["elements"]
    assert calls == ["iq","iq"]
    assert delays == [30]

def test_rate_limit_not_retried(monkeypatch):
    import geography
    from urllib.error import HTTPError
    def mock(region):
        raise HTTPError("https://example.com",429,"rate limit",{},None)
    monkeypatch.setattr(geography,"download_once",mock)
    monkeypatch.setattr(geography.time,"sleep",lambda _: pytest.fail("unexpected retry"))
    with pytest.raises(HTTPError):
        geography.download("iq")


def test_initial_catalogue_keeps_imported_peak(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import closing

    import geography

    database = tmp_path / "peaks.sqlite3"
    monkeypatch.setattr(geography, "connect", lambda: sqlite3.connect(database))
    geography.init_geography()
    with closing(sqlite3.connect(database)) as db, db:
        ident, tags = db.execute("SELECT osm_id, tags FROM geographic_peaks").fetchone()
        assert ident == 2486439408
        assert json.loads(tags)["alt_name"] == "Halgurd"
    geography.store("iq", {"elements": [peak(ident)]})
    geography.init_geography()
    with closing(sqlite3.connect(database)) as db:
        tags, = db.execute("SELECT tags FROM geographic_peaks").fetchone()
        assert json.loads(tags)["name"] == "Test peak"
