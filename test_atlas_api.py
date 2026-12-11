"""Atlas API integration and access control."""

import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

import geographic_search


def test_atlas_api(monkeypatch):

    def connect():
        db = sqlite3.connect(":memory:")

        db.execute(
            "CREATE TABLE geographic_peaks (region TEXT)"
        )

        db.execute(
            "CREATE TABLE geographic_places (region TEXT)"
        )

        db.execute(
            "CREATE TABLE public_geo_expansion "
            "(region TEXT, category TEXT)"
        )

        db.execute(
            "INSERT INTO geographic_peaks VALUES ('iq')"
        )

        db.execute(
            "INSERT INTO public_geo_expansion "
            "VALUES ('ir', 'waterfall')"
        )

        db.commit()
        return db

    monkeypatch.setattr(
        geographic_search, "connect", connect
    )

    app = FastAPI()
    app.include_router(geographic_search.router)

    with TestClient(
        app, client=("127.0.0.1", 50000)
    ) as client:

        response = client.get(
            "/api/geography/atlas-coverage"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total_records"] == 2
        assert data["navigation_verified"] is False
        assert data["coverage_complete"] is False
        assert data["offline_basemap"] is False

        old = client.get(
            "/api/geography/coverage"
        )

        assert old.status_code == 200
        assert old.json()["regions"]["iq"]["mountains"] == 1

    with TestClient(
        app, client=("192.0.2.1", 50000)
    ) as remote:

        assert remote.get(
            "/api/geography/atlas-coverage"
        ).status_code == 403
