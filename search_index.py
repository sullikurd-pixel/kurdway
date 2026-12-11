"""KurdWay persistent multilingual search index."""

import json
import re
from contextlib import closing
from database import connect
from atlas_names import search_index_text, SEARCH_INDEX_VERSION
from time import perf_counter

TABLES = [
    ("geographic_peaks", "'mountain'", "tags"),
    ("geographic_places", "kind", "names"),
    ("public_geo_expansion", "category", "tags")
]

def rebuild():
    started = perf_counter()
    total = 0

    with closing(connect()) as db:

        db.execute("PRAGMA busy_timeout=30000")
        db.execute("BEGIN IMMEDIATE")

        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS kw_search_state(
                    id INTEGER PRIMARY KEY,
                    dirty INTEGER NOT NULL
                )
            """)

            db.execute("""
                INSERT OR REPLACE INTO kw_search_state
                VALUES (1,1)
            """)

            db.execute("DROP TABLE IF EXISTS kw_search_v3")

            db.execute("""
                CREATE VIRTUAL TABLE kw_search_v3 USING fts5(
                    names,
                    aliases,
                    category UNINDEXED,
                    source UNINDEXED,
                    source_id UNINDEXED,
                    tokenize='trigram'
                )
            """)

            for table, category, field in TABLES:

                batch = []
                count = 0

                for rid, kind, raw in db.execute(
                    f"SELECT rowid,{category},{field} FROM {table}"
                ):
                    try:
                        tags = json.loads(raw)
                    except (ValueError, TypeError):
                        tags = {}

                    if not isinstance(tags, dict):
                        tags = {}

                    names = [
                        search_index_text(v)
                        for k, v in tags.items()
                        if (
                            k == "name"
                            or k.startswith("name:")
                            or k == "alt_name"
                        )
                        and isinstance(v, str)
                        and v.strip()
                    ]

                    aliases = [
                        re.sub(r"([a-z])\1+", r"\1", word)
                        for name in names
                        for word in name.split()
                    ]

                    batch.append((
                        "\n".join(names),
                        "\n".join(aliases),
                        kind,
                        table,
                        rid
                    ))

                    count += 1

                    if len(batch) >= 2000:
                        db.executemany(
                            "INSERT INTO kw_search_v3 "
                            "VALUES (?,?,?,?,?)",
                            batch
                        )
                        batch.clear()

                if batch:
                    db.executemany(
                        "INSERT INTO kw_search_v3 "
                        "VALUES (?,?,?,?,?)",
                        batch
                    )

                total += count

                print(table, "INDEXED:", count)

                for operation in ("INSERT", "UPDATE", "DELETE"):

                    trigger = (
                        f"kw_dirty_{table}_{operation.lower()}"
                    )

                    db.execute(f"""
                        CREATE TRIGGER IF NOT EXISTS {trigger}
                        AFTER {operation} ON {table}
                        BEGIN
                            UPDATE kw_search_state
                            SET dirty=1 WHERE id=1;
                        END
                    """)

            count = db.execute(
                "SELECT COUNT(*) FROM kw_search_v3"
            ).fetchone()[0]

            assert count == total

            db.execute("""
                INSERT INTO kw_search_v3(kw_search_v3)
                VALUES ('integrity-check')
            """)

            db.execute("""
                UPDATE kw_search_state
                SET dirty=0 WHERE id=1
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS kw_search_version(
                    id INTEGER PRIMARY KEY,
                    version INTEGER NOT NULL
                )
            """)

            db.execute(
                "INSERT OR REPLACE INTO kw_search_version "
                "VALUES (1,?)",
                (SEARCH_INDEX_VERSION,)
            )

            from atlas_candidate_index import build

            candidate_terms = build(db)

            print(
                "CANDIDATE TERMS INDEXED:",
                candidate_terms
            )

            db.commit()

        except BaseException:
            db.rollback()
            raise

        print("TOTAL INDEXED:", total)
        print("BUILD TIME:",
              round(perf_counter()-started, 3), "s")

        print("INDEX INTEGRITY: PASS")
        print("CHANGE DETECTION: INSTALLED")

        print("INDEX STATE:", db.execute(
            "SELECT dirty FROM kw_search_state WHERE id=1"
        ).fetchone()[0])

if __name__ == "__main__":
    rebuild()
