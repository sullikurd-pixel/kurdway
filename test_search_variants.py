
import sqlite3,json
from geographic_search import search_rows
def test_halgurd_spelling():
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE geographic_peaks(region,osm_id,latitude,longitude,tags)")
    db.execute("CREATE TABLE geographic_places(region,osm_id,latitude,longitude,kind,names)")
    db.execute("INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",("iq",2486439408,36.7411141,44.8613873,json.dumps({"name:en":"Hallgurd mountain","name:ckb":"لووتکەی چیای هەڵگورد"})))
    result=search_rows(db,"Halgurd","iq","mountain","en",5)
    assert result[0]["properties"]["name"]=="Hallgurd mountain"
    assert result[0]["properties"]["osm_id"]=="2486439408"
    assert result[0]["properties"]["navigation_verified"] is False
    assert not search_rows(db,"Halgurd","ir","mountain","en",5)
