"""Local development weather adapter; forecast, not observations or hazard advice."""
import math
import time
from collections import OrderedDict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
import httpx
import certifi
import ssl
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

router = APIRouter()
URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
USER_AGENT = "KURDWAY/0.1 (https://github.com/sullikurd-pixel/kurdway)"
CACHE = OrderedDict()
LOCK = Lock()
MIN_TTL = 10800
MAX_CACHE = 512
MAX_BYTES = 2_000_000
NEXT_REQUEST = 0.0
BLOCK_UNTIL = 0.0

def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None

def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Missing forecast timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Missing timezone")
    return parsed.astimezone(timezone.utc).isoformat()

def normalize(data):
    props = data["properties"]
    updated = timestamp(props["meta"]["updated_at"])
    rows = []
    for entry in props["timeseries"][:24]:
        t = timestamp(entry["time"])
        d = entry["data"]
        instant = d["instant"]["details"]
        period = d.get("next_1_hours") or {}
        rows.append({"time": t,
                     "temperature_c": number(instant.get("air_temperature")),
                     "wind_m_s": number(instant.get("wind_speed")),
                     "gust_m_s": number(instant.get("wind_speed_of_gust")),
                     "precipitation_next_hour_mm": number(period.get("details", {}).get("precipitation_amount"))})
    if not rows or not any(row["temperature_c"] is not None for row in rows):
        raise ValueError("Missing usable forecast")
    return {"provider": "MET Norway", "model_updated_at": updated,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "forecast": rows, "hazard_warning_coverage": "unavailable"}

def expiry(headers):
    ttl = MIN_TTL
    try:
        ttl = max(ttl, parsedate_to_datetime(headers["Expires"]).timestamp() - time.time())
    except (KeyError, ValueError, TypeError, OverflowError):
        pass
    for part in headers.get("Cache-Control", "").split(","):
        key, _, value = part.strip().partition("=")
        if key.lower() in ("max-age", "s-maxage") and value.isdigit():
            ttl = max(ttl, int(value))
    return time.monotonic() + ttl

def fetch_forecast(lat, lon):
    global NEXT_REQUEST, BLOCK_UNTIL
    key = (round(lat, 4), round(lon, 4))
    with LOCK:
        now = time.monotonic()
        if key in CACHE and CACHE[key][0] > now:
            CACHE.move_to_end(key)
            return CACHE[key][1]
        if now < max(NEXT_REQUEST, BLOCK_UNTIL):
            raise HTTPException(429, "Weather request limit; try later")
        NEXT_REQUEST = now + 5
        try:
            with httpx.Client(timeout=8, verify=ssl.create_default_context(cafile=certifi.where()),
                              follow_redirects=False, trust_env=False) as client:
                with client.stream("GET", URL, params={"lat": f"{key[0]:.4f}", "lon": f"{key[1]:.4f}"},
                                   headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                            "Accept-Encoding": "gzip, deflate"}) as response:
                    if response.status_code in (403, 429, 503):
                        retry = response.headers.get("Retry-After", "")
                        delay = 3600
                        if retry.isdigit():
                            delay = max(delay, int(retry))
                        else:
                            try:
                                delay = max(delay, parsedate_to_datetime(retry).timestamp() - time.time())
                            except (ValueError, TypeError, OverflowError):
                                pass
                        BLOCK_UNTIL = time.monotonic() + delay
                    response.raise_for_status()
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw.extend(chunk)
                        if len(raw) > MAX_BYTES:
                            raise ValueError("Oversize provider response")
                    import json
                    result = normalize(json.loads(raw))
                    until = expiry(response.headers)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            raise HTTPException(503, "Weather unavailable; no safety conclusion")
        result["latitude"] = key[0]
        result["longitude"] = key[1]
        CACHE[key] = (until, result)
        CACHE.move_to_end(key)
        while len(CACHE) > MAX_CACHE:
            CACHE.popitem(last=False)
        return result

@router.get("/api/weather")
def forecast(request: Request, lat: float = Query(ge=-90, le=90),
             lon: float = Query(ge=-180, le=180)):
    if not request.client or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403)
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise HTTPException(422, "Invalid coordinates")
    return JSONResponse(fetch_forecast(lat, lon), headers={"Cache-Control": "no-store"})
