"""Local pedestrian routing; mapped routes are not field-verified or safe by default."""
import json
import math
import os
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError
from fastapi import APIRouter, HTTPException, Request as APIRequest
from pydantic import BaseModel, Field, ConfigDict

router = APIRouter()
MAX_RESPONSE = 8 * 1024 * 1024

class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)

class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[Point] = Field(min_length=2, max_length=12)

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

def normalize_route(data):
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
    return {"geometry":{"type":"MultiLineString","coordinates":lines},
        "distance_m":round(metric(summary["length"])*1000),
        "duration_s":round(metric(summary["time"])),
        "instructions":instructions,"source":"Local Valhalla / OpenStreetMap",
        "verification":"unverified","elevation_profile":None}

def calculate(plan):
    # Fixed loopback endpoint: no arbitrary URL, redirects or proxy.
    if os.environ.get("KURDWAY_VALHALLA_ENABLED")!="1":
        raise HTTPException(503,"Local Valhalla is not configured")
    payload={"locations":[p.model_dump() for p in plan.points],"costing":"pedestrian",
             "units":"kilometers","language":"en-US","shape_format":"polyline6"}
    req=Request("http://127.0.0.1:8002/route",data=json.dumps(payload).encode(),
                headers={"Content-Type":"application/json"})
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=25) as response:
            raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE: raise ValueError("Response too large")
        return normalize_route(json.loads(raw))
    except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        raise HTTPException(503,"No usable route from local engine; check coverage and service") from None

@router.post("/api/routes/plan")
def plan_route(plan:Plan, request:APIRequest):
    if not request.client or request.client.host not in ("127.0.0.1","::1"):
        raise HTTPException(403)
    origin=request.headers.get("origin")
    if origin and origin!=str(request.base_url).rstrip("/"):
        raise HTTPException(403)
    return calculate(plan)
