import sqlite3
import json
import re
from time import perf_counter
from database import STORE
from geographic_search import search_rows, normalized

db = sqlite3.connect(
    (STORE / "development.sqlite3").as_uri() + "?mode=ro",
    uri=True
)

db.execute("BEGIN")

tables = [
    ("geographic_peaks", "'mountain'", "tags"),
    ("geographic_places", "kind", "names"),
    ("public_geo_expansion", "category", "tags")
]

cases = [
    ("Halgurd", "all", "all", "en"),
    ("Halgurd", "iq", "mountain", "en"),
    ("Hallgurd", "iq", "mountain", "en"),
    ("Hawraman", "all", "all", "en"),
    ("Kirkuk", "all", "all", "en"),
    ("Zakho", "all", "all", "en"),
    ("هەڵگورد", "iq", "mountain", "ckb"),
    ("Halgurd", "all", "all", "ku"),
    ("Oslo", "all", "all", "en"),
    ("Stockholm", "all", "all", "en"),
    ("camping", "all", "all", "en"),
    ("parking", "all", "all", "en"),
    ("mountain", "iq", "all", "en"),
    ("Ha", "all", "all", "en")
]

print("===== ORIGINAL SEARCH =====")

baseline = []

for case in cases:
    start = perf_counter()
    rows = search_rows(db, *case, 30)
    elapsed = perf_counter() - start
    baseline.append((rows, elapsed))
    print(case, len(rows), round(elapsed*1000, 2), "ms",
          flush=True)

print("===== BUILD COMPLETE SEARCH INDEX =====")

db.execute("""
CREATE VIRTUAL TABLE temp.kw_fast USING fts5(
    names,
    aliases,
    category UNINDEXED,
    source UNINDEXED,
    source_id UNINDEXED,
    tokenize='trigram'
)
""")

db.execute("""
CREATE INDEX IF NOT EXISTS temp.kw_dummy
ON kw_fast_content(c0)
""") if False else None

start = perf_counter()
total = 0

for table, category, field in tables:

    batch = []

    for rid, kind, raw in db.execute(
        f"SELECT rowid,{category},{field} FROM main.{table}"
    ):
        try:
            tags = json.loads(raw)
        except (ValueError, TypeError):
            tags = {}

        if not isinstance(tags, dict):
            tags = {}

        names = [
            normalized(v)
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

        if len(batch) >= 2000:
            db.executemany(
                "INSERT INTO kw_fast VALUES (?,?,?,?,?)",
                batch
            )
            total += len(batch)
            batch.clear()

    if batch:
        db.executemany(
            "INSERT INTO kw_fast VALUES (?,?,?,?,?)",
            batch
        )
        total += len(batch)

print("INDEXED:", total)
print("BUILD TIME:", round(perf_counter()-start, 3), "s")

db.execute("""
CREATE TEMP TABLE kw_candidates(
    source TEXT,
    source_id INTEGER,
    PRIMARY KEY(source,source_id)
)
""")

def fast_search(case):

    q, region, category, language = case
    needle = normalized(q.strip())

    # FTS5 trigram requires at least three characters.
    if len(needle) < 3 or "\x00" in needle:
        return search_rows(db, *case, 30)

    db.execute("DELETE FROM kw_candidates")

    terms = [needle]

    alias = re.sub(r"([a-z])\1+", r"\1", needle)

    if len(alias) < 3:
        return search_rows(db, *case, 30)

    if alias != needle:
        terms.append(alias)

    expression = " OR ".join(
        '"' + term.replace('"', '""') + '"'
        for term in terms
    )

    db.execute("""
        INSERT OR IGNORE INTO kw_candidates
        SELECT source,source_id FROM kw_fast
        WHERE kw_fast MATCH ?
    """, (expression,))

    # Preserve category matches, including unnamed records.
    for table, kind, field in tables:
        db.execute(f"""
            INSERT OR IGNORE INTO kw_candidates
            SELECT ?,rowid FROM main.{table}
            WHERE {kind}=?
            OR replace({kind},'_',' ')=?
        """, (table, needle, needle))

    created = []

    try:
        for table, _, _ in tables:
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

        return search_rows(db, *case, 30)

    finally:
        for table in created:
            db.execute(f"DROP VIEW temp.{table}")

print("===== COMPLETE SEARCH VALIDATION =====")

passed = 0
failed = 0
before_total = 0
after_total = 0

for case, (expected, previous) in zip(cases, baseline):

    start = perf_counter()
    actual = fast_search(case)
    elapsed = perf_counter() - start

    before_total += previous
    after_total += elapsed

    equal = actual == expected

    passed += int(equal)
    failed += int(not equal)

    print(
        "PASS" if equal else "FAIL",
        case,
        "| BEFORE:", round(previous*1000, 2), "ms",
        "| AFTER:", round(elapsed*1000, 2), "ms",
        "| RESULTS:", len(actual),
        flush=True
    )

print("===== SEARCH V3 RESULT =====")
print("PASS:", passed)
print("FAIL:", failed)
print("BEFORE TOTAL:", round(before_total, 3), "s")
print("AFTER TOTAL:", round(after_total, 3), "s")
print("DATABASE: READ ONLY")
print("APPLICATION: UNCHANGED")

db.close()

raise SystemExit(1 if failed else 0)
