"""Private multilingual geographic name index.

Original names and source observations are preserved.
Search normalization never replaces original names.
No public API or navigation approval.
"""

from atlas_names import search_index_text
from atlas_staging_names import safe_text
from atlas_unified_registry import (
    encode_identity,
    COUNTRY_BITS
)

MAX_RESULTS = 100

SOURCE_GROUPS = frozenset({
    "terrain",
    "settlement_nature",
    "trail"
})


def normalize_name(value):

    if not safe_text(value):
        raise ValueError("Invalid search name")

    return " ".join(
        search_index_text(value).split()
    )


def initialize_search(db):

    db.executescript("""
        CREATE TABLE geographic_names (
            id INTEGER PRIMARY KEY,
            identity INTEGER NOT NULL,
            source_country TEXT NOT NULL,
            source_group TEXT NOT NULL,
            observation_id INTEGER NOT NULL,
            original_name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            language TEXT NOT NULL,
            name_type TEXT NOT NULL,
            source_field TEXT NOT NULL,

            UNIQUE(
                source_group,
                observation_id,
                original_name,
                language,
                name_type,
                source_field
            )
        );

        CREATE VIRTUAL TABLE geographic_name_fts
        USING fts5(
            normalized_name,
            content='geographic_names',
            content_rowid='id',
            tokenize='trigram'
        );

        CREATE TABLE search_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)


def name_rows(
    identity,
    country,
    source,
    observation_id,
    profile
):

    encoded = encode_identity(identity)

    if country not in COUNTRY_BITS:
        raise ValueError("Invalid source country")

    if source not in SOURCE_GROUPS:
        raise ValueError("Invalid source group")

    if (
        type(observation_id) is not int
        or observation_id < 1
    ):
        raise ValueError("Invalid observation ID")

    for record in profile["recorded_names"]:

        original = record["value"]

        yield (
            encoded,
            country,
            source,
            observation_id,
            original,
            normalize_name(original),
            record.get("language") or "und",
            record["name_type"],
            record["source_field"]
        )


def insert_names(db, rows):

    db.executemany("""
        INSERT INTO geographic_names (
            identity,
            source_country,
            source_group,
            observation_id,
            original_name,
            normalized_name,
            language,
            name_type,
            source_field
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rows)


def finalize_search(db):

    db.executescript("""
        CREATE INDEX geographic_names_exact
        ON geographic_names(normalized_name);

        CREATE INDEX geographic_names_identity
        ON geographic_names(identity);

        INSERT INTO geographic_name_fts(
            geographic_name_fts
        )
        VALUES ('rebuild');
    """)

    db.execute("""
        INSERT INTO geographic_name_fts(
            geographic_name_fts, rank
        )
        VALUES ('integrity-check', 1)
    """)

    db.commit()


def search_names(db, query, limit=30):

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid result limit")

    if not isinstance(query, str):
        raise ValueError("Invalid search query")

    if len(query) > 100:
        raise ValueError("Search query too long")

    normalized = normalize_name(query)

    if len(normalized) < 2:
        raise ValueError("Search query too short")

    if len(normalized) >= 3:

        phrase = (
            '"'
            + normalized.replace('"', '""')
            + '"'
        )

        rows = db.execute("""
            SELECT n.identity,
                   n.original_name,
                   n.language,
                   n.name_type,
                   n.source_country,
                   n.source_group,
                   n.source_field

            FROM geographic_name_fts

            JOIN geographic_names AS n
              ON n.id = geographic_name_fts.rowid

            WHERE geographic_name_fts MATCH ?

            ORDER BY
                CASE
                    WHEN n.normalized_name = ? THEN 0
                    WHEN instr(n.normalized_name, ?) = 1
                        THEN 1
                    ELSE 2
                END,

                CASE n.name_type
                    WHEN 'primary' THEN 0
                    WHEN 'official' THEN 1
                    ELSE 2
                END,

                n.identity,
                n.id

            LIMIT ?
        """, (
            phrase,
            normalized,
            normalized,
            limit
        )).fetchall()

    else:

        rows = db.execute("""
            SELECT identity,
                   original_name,
                   language,
                   name_type,
                   source_country,
                   source_group,
                   source_field

            FROM geographic_names

            WHERE normalized_name = ?

            ORDER BY identity, id

            LIMIT ?
        """, (
            normalized,
            limit
        )).fetchall()

    return [
        {
            "encoded_identity": row[0],
            "matched_name": row[1],
            "language": row[2],
            "name_type": row[3],
            "source_country": row[4],
            "source_group": row[5],
            "source_field": row[6],
            "name_generated": False,
            "name_independently_verified": False,
            "region_assignment_verified": False,
            "navigation_verified": False,
            "public_release_approved": False
        }
        for row in rows
    ]
