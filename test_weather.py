from datetime import datetime, timezone
import time
import pytest
from fastapi import HTTPException
import weather

def sample():
    return {"properties": {"meta": {"updated_at": "2026-11-30T06:00:00Z"},
        "timeseries": [{"time": "2026-11-30T12:00:00Z", "data": {
            "instant": {"details": {"air_temperature": 2.5, "wind_speed": 4.0}},
            "next_1_hours": {"details": {"precipitation_amount": 0.0}}
        }}]}}

def test_normalize_preserves_missing_and_zero():
    data = weather.normalize(sample())
    row = data["forecast"][0]
    assert row["temperature_c"] == 2.5
    assert row["gust_m_s"] is None
    assert row["precipitation_next_hour_mm"] == 0
    assert data["hazard_warning_coverage"] == "unavailable"

def test_missing_forecast_rejected():
    data = sample()
    data["properties"]["timeseries"] = []
    with pytest.raises(ValueError):
        weather.normalize(data)

def test_invalid_numbers_and_timestamp():
    assert weather.number(float("nan")) is None
    assert weather.number(True) is None
    with pytest.raises(ValueError):
        weather.timestamp("2026-11-30T12:00:00")

def test_cache_and_rate_limit(monkeypatch):
    from collections import OrderedDict
    cached = {"provider": "fixture"}
    monkeypatch.setattr(weather, "CACHE", OrderedDict({(36.7, 44.8): (time.monotonic()+100, cached)}))
    monkeypatch.setattr(weather, "NEXT_REQUEST", time.monotonic()+100)
    assert weather.fetch_forecast(36.7, 44.8) is cached
    with pytest.raises(HTTPException) as exc:
        weather.fetch_forecast(36.8, 44.8)
    assert exc.value.status_code == 429

def test_minimum_cache_duration():
    before = time.monotonic()
    assert weather.expiry({}) >= before + 10800
    assert weather.expiry({"Cache-Control": "max-age=21600"}) >= before + 21600
