"""Transaction-safe indexed geographic typo search."""

import logging
import sqlite3

from atlas_names import (
    SEARCH_INDEX_VERSION,
    search_index_text
)

from atlas_candidate_index import candidates

log = logging.getLogger(__name__)

TABLES = (
    "geographic_peaks",
    "geographic_places",
    "public_geo_expansion"
)


def indexed_fuzzy(db, q, region, category, language, limit):
    from geographic_search import search_rows

    def fallback():
        return search_rows(
            db, q, region, category,
            language, limit, fuzzy=True
        )

    needle = search_index_text(q.strip())

    # Preserve existing behavior for longer queries
    # until two-edit candidate coverage is implemented.
    if not 5 <= len(needle) <= 8:
        return fallback()

    created = []
    own_transaction = not db.in_transaction

    try:
        if own_transaction:
            db.execute("BEGIN")

        state = db.execute(
            "SELECT dirty FROM kw_search_state WHERE id=1"
        ).fetchone()

        version = db.execute(
            "SELECT version FROM kw_search_version WHERE id=1"
        ).fetchone()

        if (
            state != (0,)
            or version != (SEARCH_INDEX_VERSION,)
        ):
            return fallback()

        rows = candidates(
            db, q, region, category
        )

        if not rows:
            return []

        db.execute("""
            CREATE TEMP TABLE IF NOT EXISTS kw_fuzzy_candidates(
                source TEXT NOT NULL,
                source_id INTEGER NOT NULL,
                PRIMARY KEY(source, source_id)
            )
        """)

        db.execute("DELETE FROM kw_fuzzy_candidates")

        db.executemany("""
            INSERT OR IGNORE INTO kw_fuzzy_candidates
            VALUES (?,?)
        """, [
            (source, ident)
            for _, source, ident in rows
        ])

        for table in TABLES:

            db.execute(f"""
                CREATE TEMP VIEW {table} AS
                SELECT original.*
                FROM kw_fuzzy_candidates AS candidate
                JOIN main.{table} AS original
                    ON original.rowid = candidate.source_id
                WHERE candidate.source = '{table}'
            """)

            created.append(table)

        return search_rows(
            db, q, region, category,
            language, limit, fuzzy=True
        )

    except sqlite3.Error:

        log.warning(
            "Candidate index unavailable; using fallback"
        )

        for table in reversed(created):
            db.execute(
                f"DROP VIEW IF EXISTS temp.{table}"
            )

        created.clear()

        return fallback()

    finally:

        for table in reversed(created):
            db.execute(
                f"DROP VIEW IF EXISTS temp.{table}"
            )

        if own_transaction and db.in_transaction:
            db.rollback()
