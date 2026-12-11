"""KurdWay indexed search with legacy fallback."""

import sqlite3
import re
import logging
from atlas_names import query_variants, search_index_text, SEARCH_INDEX_VERSION

logger = logging.getLogger(__name__)

TABLES = [
    ("geographic_peaks", "'mountain'"),
    ("geographic_places", "kind"),
    ("public_geo_expansion", "category")
]

def indexed_search(db, q, region, category, language, limit):

    from geographic_search import search_rows, normalized

    def legacy():
        return search_rows(
            db, q, region, category, language, limit
        )

    needle = search_index_text(q.strip())
    alias = re.sub(r"([a-z])\1+", r"\1", needle)

    if len(needle) < 3 or "\x00" in needle:
        return legacy()

    # Short folded aliases can only affect legacy matching
    # when the repeated-letter matching rule is applicable.
    if (
        len(alias) < 3
        and len(needle) >= 5
        and needle.isascii()
        and needle.isalpha()
    ):
        # Preserve legacy repeated-letter matches by
        # checking the short alias through LIKE below.
        short_alias = alias
    else:
        short_alias = None

    created = []
    own_transaction = not db.in_transaction

    try:
        if own_transaction:
            db.execute("BEGIN")

        state = db.execute(
            "SELECT dirty FROM kw_search_state WHERE id=1"
        ).fetchone()

        if state != (0,):
            return legacy()

        version = db.execute(
            "SELECT version FROM kw_search_version WHERE id=1"
        ).fetchone()

        if version != (SEARCH_INDEX_VERSION,):
            return legacy()

        db.execute("""
            CREATE TEMP TABLE IF NOT EXISTS kw_candidates(
                source TEXT,
                source_id INTEGER,
                PRIMARY KEY(source,source_id)
            )
        """)

        db.execute("DELETE FROM kw_candidates")

        expression = " OR ".join(
            '"' + term.replace('"', '""') + '"'
            for term in dict.fromkeys(
                [*query_variants(needle), *query_variants(alias)]
            )
            if len(term) >= 3
        )

        db.execute("""
            INSERT OR IGNORE INTO kw_candidates
            SELECT source,source_id FROM kw_search_v3
            WHERE kw_search_v3 MATCH ?
        """, (expression,))

        if short_alias:
            # The aliases column contains normalized words.
            # Match complete words, not arbitrary substrings.
            db.execute("""
                INSERT OR IGNORE INTO kw_candidates
                SELECT source,source_id FROM kw_search_v3
                WHERE instr(
                    char(10) || aliases || char(10),
                    char(10) || ? || char(10)
                ) > 0
            """, (short_alias,))

        for table, kind in TABLES:

            db.execute(f"""
                INSERT OR IGNORE INTO kw_candidates
                SELECT ?,rowid FROM main.{table}
                WHERE {kind}=?
                OR replace({kind},'_',' ')=?
            """, (table, needle, needle))

        if not db.execute(
            "SELECT 1 FROM kw_candidates LIMIT 1"
        ).fetchone():
            return []

        for table, _ in TABLES:

            db.execute(f"""
                CREATE TEMP VIEW {table} AS
                SELECT original.*
                FROM kw_candidates AS candidate
                JOIN main.{table} AS original
                ON original.rowid=candidate.source_id
                WHERE candidate.source='{table}'
                ORDER BY original.rowid
            """)

            created.append(table)

        return legacy()

    except sqlite3.Error:
        logger.warning("Indexed search unavailable; using legacy")

        for table in reversed(created):
            db.execute(f"DROP VIEW IF EXISTS temp.{table}")

        created.clear()

        return legacy()

    finally:

        for table in reversed(created):
            db.execute(f"DROP VIEW IF EXISTS temp.{table}")

        if own_transaction and db.in_transaction:
            db.rollback()
