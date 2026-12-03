
import sqlite3,json
from KURDWAY_GEODATA_EXPANSION_BUILD import schema
from geo_expansion_search import expanded_ranked
def test_expanded_search_and_geometry_reference():
    db=sqlite3.connect(":memory:");schema(db)
    for group,typ,i,geo in [("attractions","node",1,{"type":"Point","coordinates":[44,36]}),("shapes","way",2,{"type":"LineString","coordinates":[[44,36],[44.1,36.1]]})]:
        db.execute("INSERT INTO public_geo_expansion VALUES(?,?,?,?,?,?,?,?,?,?,?)",(group,"iq",typ,i,"spring",json.dumps(geo),json.dumps({"name":"Test spring","name:ckb":"کانی"}),44,36,44.1,36.1))
    found=expanded_ranked(db,"spring","iq","spring","ckb",10)
    assert len(found)==2
    assert {x[3]["properties"]["position_type"] for x in found}=={"mapped_point","geometry_reference"}
    assert all(x[3]["properties"]["name"]=="کانی" for x in found)
    assert not expanded_ranked(db,"spring","ir","all","en",10)
def test_missing_expansion_table():
    assert expanded_ranked(sqlite3.connect(":memory:"),"spring","all","all","en",10)==[]
