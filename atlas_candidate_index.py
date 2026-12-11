"""Indexed candidate discovery for geographic spelling errors."""

import json
import re

from atlas_names import search_index_text
from atlas_search_intelligence import fuzzy_rank

TABLES = (
    ("geographic_peaks", "'mountain'", "tags"),
    ("geographic_places", "kind", "names"),
    ("public_geo_expansion", "category", "tags"),
)

MAX_TERM_LENGTH = 40
MAX_CANDIDATES = 2000


def terms(value):
    if not isinstance(value, str):
        return set()

    value = search_index_text(value)

    result = set()

    for word in [value.strip(), *value.split()]:

        if not word.isalpha():
            continue

        if not 4 <= len(word) <= MAX_TERM_LENGTH:
            continue

        result.add(word)

        if word.isascii():
            folded = re.sub(
                r"([a-z])\1+", r"\1", word
            )

            if len(folded) >= 4:
                result.add(folded)

    return result


def signatures(word):
    """Original term and all single-deletion signatures."""

    return {
        word,
        *(
            word[:i] + word[i + 1:]
            for i in range(len(word))
        )
    }


def source_names(raw):

    try:
        tags = json.loads(raw)
    except (ValueError, TypeError):
        return []

    if not isinstance(tags, dict):
        return []

    return [
        value
        for key, value in tags.items()
        if (
            key == "name"
            or key.startswith("name:")
            or key == "alt_name"
        )
        and isinstance(value, str)
    ]


def build(db):
    """Build derived candidate tables in a caller transaction."""

    db.execute("DROP TABLE IF EXISTS kw_typo_keys")
    db.execute("DROP TABLE IF EXISTS kw_typo_terms")
    db.execute("DROP TABLE IF EXISTS kw_typo_objects")

    db.execute("""
        CREATE TABLE kw_typo_terms(
            id INTEGER PRIMARY KEY,
            term TEXT NOT NULL UNIQUE
        )
    """)

    db.execute("""
        CREATE TABLE kw_typo_keys(
            signature TEXT NOT NULL,
            term_id INTEGER NOT NULL,
            PRIMARY KEY(signature, term_id)
        ) WITHOUT ROWID
    """)

    db.execute("""
        CREATE TABLE kw_typo_objects(
            term_id INTEGER NOT NULL,
            source TEXT NOT NULL,
            source_id INTEGER NOT NULL,
            region TEXT NOT NULL,
            category TEXT NOT NULL,
            PRIMARY KEY(
                term_id, source, source_id
            )
        ) WITHOUT ROWID
    """)

    known = {}

    queries = (
        (
            "geographic_peaks",
            "SELECT rowid,region,'mountain',tags "
            "FROM geographic_peaks"
        ),
        (
            "geographic_places",
            "SELECT rowid,region,kind,names "
            "FROM geographic_places"
        ),
        (
            "public_geo_expansion",
            "SELECT rowid,region,category,tags "
            "FROM public_geo_expansion"
        )
    )

    for table, sql in queries:

        count = 0

        for rid, region, kind, raw in db.execute(sql):

            words = set()

            for name in source_names(raw):
                words.update(terms(name))

            for word in sorted(words):

                ident = known.get(word)

                if ident is None:

                    cursor = db.execute(
                        "INSERT INTO kw_typo_terms(term) "
                        "VALUES (?)",
                        (word,)
                    )

                    ident = cursor.lastrowid
                    known[word] = ident

                    db.executemany("""
                        INSERT INTO kw_typo_keys
                        VALUES (?,?)
                    """, [
                        (key, ident)
                        for key in sorted(signatures(word))
                    ])

                db.execute("""
                    INSERT OR IGNORE INTO kw_typo_objects
                    VALUES (?,?,?,?,?)
                """, (
                    ident, table, rid,
                    region, kind
                ))

            count += 1

        print(table, "PROCESSED:", count)

    return len(known)


def candidates(db, query, region="all", category="all"):

    if not isinstance(query, str) or len(query) > 100:
        return []

    needle = search_index_text(query.strip())

    if (
        not needle.isalpha()
        or not 5 <= len(needle) <= MAX_TERM_LENGTH
    ):
        return []

    keys = set()

    for word in terms(needle):
        keys.update(signatures(word))

    if not keys:
        return []

    sql = """
        SELECT DISTINCT
            obj.source,
            obj.source_id,
            term.term
        FROM kw_typo_keys AS keys
        JOIN kw_typo_terms AS term
            ON term.id = keys.term_id
        JOIN kw_typo_objects AS obj
            ON obj.term_id = term.id
        WHERE keys.signature IN (
            SELECT value FROM json_each(?)
        )
          AND (? = 'all' OR obj.region = ?)
          AND (? = 'all' OR obj.category = ?)
    """

    params = (
        json.dumps(sorted(keys)),
        region, region,
        category, category
    )

    result = {}

    for source, ident, word in db.execute(sql, params):

        rank = fuzzy_rank(needle, [word])

        if rank is None:
            continue

        key = (source, ident)

        result[key] = min(
            result.get(key, float("inf")),
            rank
        )

    ranked = sorted(
        (rank, source, ident)
        for (source, ident), rank in result.items()
    )

    return ranked[:MAX_CANDIDATES]
