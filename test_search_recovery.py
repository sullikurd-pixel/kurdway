"""Regression tests for search index recovery."""

import sqlite3
import search_maintenance as maintenance


def test_missing_index_recovers(monkeypatch):
    db = sqlite3.connect(":memory:")
    calls = []

    monkeypatch.setattr(
        maintenance, "connect", lambda: db
    )

    monkeypatch.setattr(
        maintenance, "rebuild",
        lambda: calls.append("rebuild")
    )

    maintenance.maintain()

    assert calls == ["rebuild"]


def test_dirty_index_recovers(monkeypatch):
    db = sqlite3.connect(":memory:")
    calls = []

    db.execute("""
        CREATE TABLE kw_search_state(
            id INTEGER PRIMARY KEY,
            dirty INTEGER
        )
    """)

    db.execute(
        "INSERT INTO kw_search_state VALUES(1,1)"
    )

    monkeypatch.setattr(
        maintenance, "connect", lambda: db
    )

    monkeypatch.setattr(
        maintenance, "rebuild",
        lambda: calls.append("rebuild")
    )

    maintenance.maintain()

    assert calls == ["rebuild"]


def test_healthy_index_untouched(monkeypatch):
    db = sqlite3.connect(":memory:")
    calls = []

    db.execute("""
        CREATE TABLE kw_search_state(
            id INTEGER PRIMARY KEY,
            dirty INTEGER
        )
    """)

    db.execute(
        "INSERT INTO kw_search_state VALUES(1,0)"
    )

    db.execute(
        "CREATE TABLE kw_search_v3(names TEXT)"
    )
    db.execute("CREATE TABLE kw_typo_terms(id INTEGER)")
    db.execute("CREATE TABLE kw_typo_keys(id INTEGER)")
    db.execute("CREATE TABLE kw_typo_objects(id INTEGER)")

    db.execute(
        "CREATE TABLE kw_search_version("
        "id INTEGER PRIMARY KEY, version INTEGER)"
    )

    db.execute(
        "INSERT INTO kw_search_version VALUES(1,?)",
        (maintenance.SEARCH_INDEX_VERSION,)
    )

    for table in (
        "geographic_peaks",
        "geographic_places",
        "public_geo_expansion"
    ):
        db.execute(
            f"CREATE TABLE {table}(name TEXT)"
        )

        for operation in (
            "insert", "update", "delete"
        ):
            db.execute(f"""
                CREATE TRIGGER
                kw_dirty_{table}_{operation}
                AFTER {operation} ON {table}
                BEGIN
                    SELECT 1;
                END
            """)

    monkeypatch.setattr(
        maintenance, "connect", lambda: db
    )

    monkeypatch.setattr(
        maintenance, "rebuild",
        lambda: calls.append("rebuild")
    )

    maintenance.maintain()

    assert calls == []
