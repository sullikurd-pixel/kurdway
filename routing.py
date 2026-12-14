"""Local pedestrian routing; mapped routes are not field-verified or safe by default."""
import json
import math
import time
from elevation_profile import build_elevation_profile
from trail_geometry import distance
import os
from typing import Literal
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError
from fastapi import APIRouter, HTTPException, Request as APIRequest
from pydantic import BaseModel, Field, ConfigDict

import api_access

router = APIRouter(route_class=api_access.MemberRoute)
MAX_RESPONSE = 8 * 1024 * 1024

class Point(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)

class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    points: list[Point] = Field(min_length=2, max_length=12)
    activity: Literal["walking","hiking","cycling","mtb","running"] = "hiking"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def decode_shape(encoded):
    if not isinstance(encoded,str) or not encoded or len(encoded)>2000000:
        raise ValueError("Invalid shape")
    result=[]; index=0; lat=lon=0
    while index<len(encoded):
        pair=[]
        for _ in range(2):
            value=shift=0
            while True:
                if index>=len(encoded) or shift>30:
                    raise ValueError("Malformed polyline")
                n=ord(encoded[index])-63; index+=1
                if not 0<=n<=63:
                    raise ValueError("Malformed polyline")
                value|=(n&31)<<shift
                if n<32: break
                shift+=5
            pair.append(~(value>>1) if value&1 else value>>1)
        lat+=pair[0]; lon+=pair[1]
        if abs(lat)>90000000 or abs(lon)>180000000 or len(result)>=100000:
            raise ValueError("Invalid route geometry")
        result.append([lon/1e6,lat/1e6])
    if len(result)<2: raise ValueError("Incomplete route")
    return result

def metric(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value<0:
        raise ValueError("Invalid route metric")
    return value

def waypoint_offsets(lines, plan, *, separate_legs):
    """Apply the existing 100 m snap budget to every requested waypoint."""
    targets = [(point.lon, point.lat) for point in plan.points]
    start = distance(lines[0][0], targets[0])
    end = distance(lines[-1][-1], targets[-1])
    if max(start, end) > 100:
        raise ValueError("Mapped route does not reach requested endpoints")
    if separate_legs:
        if len(lines) != len(targets) - 1:
            raise ValueError("Missing route leg")
        for before, after, via in zip(lines, lines[1:], targets[1:-1]):
            if (distance(before[-1], after[0]) > 5
                    or max(distance(before[-1], via), distance(after[0], via)) > 100):
                raise ValueError("Disconnected or misplaced route leg")
    else:
        # BRouter returns a single polyline. Require in-order shape evidence.
        remaining = iter(lines[0])
        for via in targets[1:-1]:
            if not any(distance(point, via) <= 100 for point in remaining):
                raise ValueError("Missing intermediate waypoint")
    return {"start": round(start), "end": round(end)}


def normalize_route(data, plan=None):
    trip=data["trip"]
    if trip.get("status",0)!=0 or trip.get("units")!="kilometers":
        raise ValueError("Routing failed or unexpected units")
    legs=trip["legs"]
    if not isinstance(legs,list) or not 1<=len(legs)<=11:
        raise ValueError("Missing route legs")
    lines=[]; instructions=[]
    for leg in legs:
        lines.append(decode_shape(leg["shape"]))
        for step in leg.get("maneuvers",[]):
            if len(instructions)>=5000: raise ValueError("Too many instructions")
            instructions.append({"instruction":str(step.get("instruction",""))[:500],
                "distance_m":round(metric(step["length"])*1000),
                "duration_s":round(metric(step["time"]))})
    if sum(map(len,lines))>100000: raise ValueError("Route too large")
    summary=trip["summary"]
    offsets = waypoint_offsets(lines, plan, separate_legs=True) if plan is not None else None
    return {"geometry":{"type":"MultiLineString","coordinates":lines},
        "endpoint_offsets_m": offsets,
        "distance_m":round(metric(summary["length"])*1000),
        "duration_s":round(metric(summary["time"])),
        "instructions":instructions,"source":"Local Valhalla / OpenStreetMap",
        "verification":"unverified","elevation_profile":None}

def normalize_brouter(data, plan):
    if data["type"] != "FeatureCollection":
        raise ValueError("Invalid collection")
    features = [f for f in data["features"] if f.get("geometry", {}).get("type") == "LineString"]
    if len(features) != 1:
        raise ValueError("Expected one route")
    f = features[0]
    coords = f["geometry"]["coordinates"]
    if not 2 <= len(coords) <= 100000:
        raise ValueError("Invalid route size")
    line = []
    heights = []
    for p in coords:
        if len(p) not in (2, 3) or any(type(v) not in (int, float) or not math.isfinite(v) for v in p):
            raise ValueError("Invalid coordinate")
        if abs(p[0]) > 180 or abs(p[1]) > 90:
            raise ValueError("Invalid coordinate")
        line.append(p[:2])
        heights.append(p[2] if len(p) == 3 and -12000 <= p[2] <= 10000 else None)
    offsets = waypoint_offsets([line], plan, separate_legs=False)
    props = f["properties"]
    return {"geometry":{"type":"MultiLineString","coordinates":[line]},
            "distance_m":round(metric(float(props["track-length"]))),
            "duration_s":round(metric(float(props["total-time"]))),
            "ascent_m":round(metric(float(props["filtered ascend"]))),
            "heights":[heights], "instructions":[],
            "endpoint_offsets_m":offsets,
            "source":"Local BRouter / OpenStreetMap",
            "verification":"unverified", "elevation_profile":build_elevation_profile(coords)}

BROUTER_PROFILES = {'walking':'hiking-mountain','hiking':'hiking-mountain','cycling':'trekking','mtb':'mtb','running':'hiking-mountain'}

def calculate_brouter(plan):
    from trail_safety import check_waypoints, check_route
    check_waypoints(plan)
    from urllib.parse import urlencode
    params = urlencode({"lonlats":"|".join(f"{p.lon},{p.lat}" for p in plan.points),
                        "profile":BROUTER_PROFILES[plan.activity],"alternativeidx":"0","format":"geojson"})
    # Never place coordinates in a URL. GET-only engines must fail closed.
    req = Request("http://127.0.0.1:17777/brouter", data=params.encode("ascii"),
                  headers={"Content-Type": "application/x-www-form-urlencoded",
                           "Cache-Control": "no-store", "Accept": "application/geo+json, application/vnd.geo+json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=25) as response:
            if response.status != 200:
                raise ValueError("Incomplete BRouter response")
            raw = response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:
            raise ValueError("Response too large")
        return check_route(normalize_brouter(json.loads(raw), plan))
    except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        raise HTTPException(503,"No usable local BRouter route. Check coverage, mapped trail and service.") from None

def calculate(plan):
    from trail_safety import check_waypoints, check_route
    check_waypoints(plan)
    if os.environ.get("KURDWAY_BROUTER_ENABLED")=="1":
        return calculate_brouter(plan)
    # Fixed loopback endpoint: no arbitrary URL, redirects or proxy.
    if os.environ.get("KURDWAY_VALHALLA_ENABLED")!="1":
        raise HTTPException(503,"Local Valhalla is not configured")
    payload={"locations":[p.model_dump() for p in plan.points],"costing":"bicycle" if plan.activity in ("cycling","mtb") else "pedestrian",
             "units":"kilometers","language":"en-US","shape_format":"polyline6"}
    req=Request("http://127.0.0.1:8002/route",data=json.dumps(payload).encode(),
                headers={"Content-Type":"application/json"})
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=25) as response:
            raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE: raise ValueError("Response too large")
        return check_route(normalize_route(json.loads(raw), plan))
    except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        raise HTTPException(503,"No usable route from local engine; check coverage and service") from None

class StageFix(Point):
    accuracy: float = Field(ge=0, le=20, allow_inf_nan=False)
    time: float = Field(gt=0, allow_inf_nan=False)


class StagePlan(BaseModel):
    """Select a reviewed record. No client-supplied geometry or approval fields."""
    model_config = ConfigDict(extra="forbid", strict=True)
    stage: Literal["access", "ascent", "return"]
    region: Literal["iq", "ir", "tr", "sy"]
    mountain_osm_id: int = Field(gt=0, le=2**53-1)
    trip_id: str = Field(min_length=1, max_length=128)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    fix: StageFix


def _current_fix(fix):
    if not 0 <= time.time()*1000 - fix.time <= 10_000:
        raise HTTPException(409, "Fresh location required")


def calculate_stage(plan):
    """Revalidate the catalogue on every stage. Never reverse an outbound line."""
    from mountain_trip_catalogue import find_mountain_trips
    from trail_safety import check_waypoints
    _current_fix(plan.fix)
    catalogue = find_mountain_trips(plan.region, plan.mountain_osm_id, include_access=True)
    trip = next((t for t in catalogue["trips"] if t["id"] == plan.trip_id
                 and t["revision"] == plan.revision and t["navigation_allowed"] is True), None)
    if not trip or not catalogue["navigation_allowed"]:
        raise HTTPException(409, "Reviewed round trip unavailable or changed")
    origin = [plan.fix.lon, plan.fix.lat]
    target = trip["summit"] if plan.stage == "return" else trip["trailhead"]
    gap = distance(origin, target)
    if plan.stage != "access" and gap + plan.fix.accuracy > 35:
        raise HTTPException(409, "Stage start not confirmed")
    route = Plan(points=[Point(lon=x, lat=y) for x, y in (origin, trip["trailhead"])])
    check_waypoints(route)
    if plan.stage == "ascent":
        return dict(trip["stages"]["ascent"], revision=trip["revision"])

    # Dynamic stages require a separate calculation in the requested direction.
    result = calculate(route)
    _current_fix(plan.fix)
    lines = result["geometry"]["coordinates"]
    if (len(lines) != 1 or distance(lines[0][0], origin) > 10
            or distance(lines[0][-1], trip["trailhead"]) > 10
            or result["duration_s"] <= 0 or result["distance_m"] <= 0):
        raise HTTPException(409, "Incomplete stage coverage")
    reviewed = trip["stages"].get(plan.stage)
    # Exact directed agreement only. Snapping or similar endpoints cannot grant access.
    matched = bool(reviewed and reviewed["navigation_allowed"] is True
                   and reviewed["geometry"]["coordinates"] == lines[0])
    return dict(result, stage=plan.stage, revision=trip["revision"],
                coverage="reviewed_line" if matched else "mapped_only",
                validation="reviewed_match" if matched else "unverified",
                navigation_allowed=matched)


def _revalidate(plan, result):
    from trail_safety import check_lines, check_waypoints
    from mountain_trip_catalogue import find_mountain_trips
    if isinstance(plan, Plan):
        check_waypoints(plan)
        result["verification"] = "unverified"
        result["navigation_allowed"] = False
    else:
        catalogue = find_mountain_trips(plan.region, plan.mountain_osm_id, include_access=True)
        if not catalogue["navigation_allowed"] or not any(
                t["id"] == plan.trip_id and t["revision"] == plan.revision
                and t["navigation_allowed"] is True for t in catalogue["trips"]):
            raise HTTPException(409)
        _current_fix(plan.fix)
        check_lines([[[plan.fix.lon, plan.fix.lat]] * 2])
        if result.get("navigation_allowed") is not True:
            raise HTTPException(409)
    geometry = result["geometry"]
    check_lines([geometry["coordinates"]] if geometry["type"] == "LineString"
                else geometry["coordinates"])


@router.post("/api/v1/routes/plan")
@router.post("/api/routes/plan")
def plan_route(plan: Plan | StagePlan, request: APIRequest):
    if not api_access.engine.acquire(blocking=False):
        raise HTTPException(429)
    try:
        result = calculate_stage(plan) if isinstance(plan, StagePlan) else calculate(plan)
        _revalidate(plan, result)
        if api_access.principal(request) != request.state.member:
            raise HTTPException(401)
        if isinstance(plan, StagePlan):
            _current_fix(plan.fix)
        return result
    finally:
        api_access.engine.release()
