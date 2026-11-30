import pytest
from pydantic import ValidationError
from routing import Plan, BROUTER_PROFILES

def test_activity_profiles():
    points=[{"lat":57.7,"lon":11.9},{"lat":57.71,"lon":11.91}]
    for activity,profile in [("walking","hiking-mountain"),("hiking","hiking-mountain"),("cycling","trekking"),("mtb","mtb"),("running","hiking-mountain")]:
        assert BROUTER_PROFILES[Plan(points=points,activity=activity).activity]==profile
    with pytest.raises(ValidationError):
        Plan(points=points,activity="../other")
