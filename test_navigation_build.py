
import sqlite3,json
from geographic_search import search_rows
def test_navigation_search_real_rows():
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE geographic_peaks(region,osm_id,latitude,longitude,tags)")
    db.execute("CREATE TABLE geographic_places(region,osm_id,latitude,longitude,kind,names)")
    db.execute("INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",("iq",1,36,44,json.dumps({"name":"Halgurd","name:ckb":"هەڵگورد","ele":"3607"})))
    db.execute("INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",("iq",2,36,44,"city",json.dumps({"name":"Erbil","name:ckb":"هەولێر"})))
    assert search_rows(db,"هەولێر","iq","city","ckb",30)[0]["properties"]["name"]=="هەولێر"
    assert search_rows(db,"halgurd","ir","all","en",30)==[]
    f=search_rows(db,"halgurd","all","mountain","en",30)[0]
    assert f["geometry"]["coordinates"]==[44,36]
    assert f["properties"]["navigation_verified"] is False
    assert search_rows(db,"unknown","all","all","en",30)==[]
