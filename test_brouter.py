import pytest
from routing import Plan, normalize_brouter

def test_local_brouter_response():
    plan=Plan(points=[{"lon":45.43,"lat":35.56},{"lon":45.44,"lat":35.57}])
    data={"type":"FeatureCollection","features":[{"properties":{"track-length":"2511","total-time":"1917","filtered ascend":"49"},"geometry":{"type":"LineString","coordinates":[[45.429949,35.559866,834.75],[45.440027,35.570046,882.75]]}}]}
    result=normalize_brouter(data,plan)
    assert result["distance_m"]==2511
    assert result["duration_s"]==1917
    assert result["ascent_m"]==49
    assert result["verification"]=="unverified"
    assert result["heights"]==[[834.75,882.75]]
    data["features"][0]["geometry"]["coordinates"][-1]=[45.5,35.6,900]
    with pytest.raises(ValueError):
        normalize_brouter(data,plan)


def test_destination_offset_reported():
    plan=Plan(points=[{'lon':45.43,'lat':35.56},{'lon':45.44,'lat':35.57}])
    data={'type':'FeatureCollection','features':[{'properties':{'track-length':'2511','total-time':'1917','filtered ascend':'49'},'geometry':{'type':'LineString','coordinates':[[45.43,35.56],[45.44,35.5695]]}}]}
    result=normalize_brouter(data,plan)
    assert 50 <= result['endpoint_offsets_m']['end'] <= 60
    assert result['endpoint_offsets_m']['start']==0
