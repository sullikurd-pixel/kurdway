import sqlite3
import json
import re
import unicodedata
from time import perf_counter
from contextlib import closing
from database import connect

def normalize(s):
    return "".join(
        c for c in unicodedata.normalize("NFKD", s.casefold())
        if not unicodedata.combining(c)
    )

def folded(s):
    return re.sub(r"([a-z])\1+", r"\1", s)

index = sqlite3.connect(":memory:")

index.execute("""
CREATE VIRTUAL TABLE fast_search USING fts5(
    names,
    aliases,
    region UNINDEXED,
    category UNINDEXED,
    osm_id UNINDEXED,
    source_table UNINDEXED,
    tokenize='trigram'
)
""")

tables = [
    ("geographic_peaks", "'mountain'", "tags"),
    ("geographic_places", "kind", "names"),
    ("public_geo_expansion", "category", "tags")
]

started = perf_counter()
total = 0

print("===== BUILD FAST SEARCH INDEX =====")

with closing(connect()) as db:

    db.execute("PRAGMA query_only=ON")

    for table, category, field in tables:

        count = 0
        batch = []

        sql = (
            f"SELECT region,osm_id,{category},{field} "
            f"FROM {table}"
        )

        for region, osm_id, kind, raw in db.execute(sql):

            try:
                tags = json.loads(raw)
            except (TypeError, ValueError):
                continue

            if not isinstance(tags, dict):
                continue

            names = [
                normalize(v)
                for k, v in tags.items()
                if (
                    k == "name"
                    or k.startswith("name:")
                    or k == "alt_name"
                )
                and isinstance(v, str)
                and v.strip()
            ]

            if not names:
                continue

            aliases = [
                folded(word)
                for name in names
                for word in name.split()
            ]

            batch.append((
                "\n".join(names),
                "\n".join(aliases),
                region,
                kind,
                str(osm_id),
                table
            ))

            count += 1

            if len(batch) >= 2000:
                index.executemany(
                    "INSERT INTO fast_search VALUES (?,?,?,?,?,?)",
                    batch
                )
                batch.clear()

        if batch:
            index.executemany(
                "INSERT INTO fast_search VALUES (?,?,?,?,?,?)",
                batch
            )

        total += count
        print(table, "INDEXED:", count)

index.commit()

print("TOTAL INDEXED:", total)
print("BUILD TIME:", round(perf_counter()-started, 3), "s")

print("\n===== FAST SEARCH BENCHMARK =====")

for query in [
    "Halgurd",
    "Hawraman",
    "Kirkuk",
    "Zakho",
    "هەڵگورد",
    "Oslo",
    "Stockholm"
]:

    q = normalize(query)
    term = '"' + q.replace('"', '""') + '"'

    times = []

    for i in range(5):

        start = perf_counter()

        rows = index.execute("""
            SELECT region, category, osm_id, source_table
            FROM fast_search
            WHERE fast_search MATCH ?
            LIMIT 60
        """, (term,)).fetchall()

        times.append((perf_counter()-start)*1000)

    print(
        query,
        "| RESULTS:", len(rows),
        "| MEDIAN:", round(sorted(times)[2], 2), "ms",
        "| MAX:", round(max(times), 2), "ms"
    )

print("\n===== INDEX INTEGRITY =====")

count = index.execute(
    "SELECT COUNT(*) FROM fast_search"
).fetchone()[0]

assert count == total

print("INDEX INTEGRITY: PASS")
print("ORIGINAL DATABASE: UNCHANGED")
print("PRODUCTION SEARCH: UNCHANGED")
print("===== FERDIG =====")

index.close()
