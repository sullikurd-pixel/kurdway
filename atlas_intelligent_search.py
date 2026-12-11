"""Private identity-grouped multilingual geographic search."""

from atlas_staging_search import normalize_name
from atlas_staging_names import LANGUAGES
from atlas_unified_registry import decode_identity, COUNTRY_BITS

MAX_RESULTS = 100


def intelligent_search(
    db,
    query,
    language="en",
    country="all",
    limit=30
):

    if not isinstance(query, str):
        raise ValueError("Invalid query")

    if not 1 <= len(query) <= 100:
        raise ValueError("Invalid query length")

    if not isinstance(language, str):
        raise ValueError("Invalid language")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if not isinstance(country, str):
        raise ValueError("Invalid country")

    if country != "all" and country not in COUNTRY_BITS:
        raise ValueError("Invalid country")

    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError("Invalid result limit")

    normalized = normalize_name(query)

    if not normalized:
        raise ValueError("Empty normalized query")

    phrase = '"' + normalized.replace('"', '""') + '"'

    parameters = {
        "query": normalized,
        "phrase": phrase,
        "language": language,
        "country": country,
        "limit": limit
    }

    if len(normalized) >= 3:

        rows = db.execute("""
            WITH candidates AS (
                SELECT n.*,

                    CASE
                        WHEN n.normalized_name = :query THEN 0
                        WHEN instr(n.normalized_name, :query) = 1 THEN 1
                        ELSE 2
                    END AS match_rank,

                    CASE
                        WHEN language = :language THEN 0
                        WHEN language = 'und' THEN 1
                        ELSE 2
                    END AS language_rank,

                    CASE name_type
                        WHEN 'primary' THEN 0
                        WHEN 'official' THEN 1
                        ELSE 2
                    END AS type_rank

                FROM geographic_name_fts

                JOIN geographic_names AS n
                  ON n.id = geographic_name_fts.rowid

                WHERE geographic_name_fts MATCH :phrase

                  AND (
                      :country = 'all'
                      OR source_country = :country
                  )
            ),

            grouped AS (
                SELECT *,

                    ROW_NUMBER() OVER (
                        PARTITION BY identity

                        ORDER BY
                            match_rank,
                            language_rank,
                            type_rank,
                            id
                    ) AS identity_rank

                FROM candidates
            )

            SELECT identity,
                   original_name,
                   language,
                   name_type,
                   source_country,
                   source_group,
                   source_field,
                   match_rank

            FROM grouped

            WHERE identity_rank = 1

            ORDER BY match_rank,
                     language_rank,
                     type_rank,
                     identity

            LIMIT :limit
        """, parameters).fetchall()

    else:

        rows = db.execute("""
            WITH grouped AS (
                SELECT *,

                    CASE
                        WHEN language = :language THEN 0
                        WHEN language = 'und' THEN 1
                        ELSE 2
                    END AS language_rank,

                    ROW_NUMBER() OVER (
                        PARTITION BY identity

                        ORDER BY

                            CASE
                                WHEN language = :language THEN 0
                                WHEN language = 'und' THEN 1
                                ELSE 2
                            END,

                            CASE name_type
                                WHEN 'primary' THEN 0
                                WHEN 'official' THEN 1
                                ELSE 2
                            END,

                            id
                    ) AS identity_rank

                FROM geographic_names

                WHERE normalized_name = :query

                  AND (
                      :country = 'all'
                      OR source_country = :country
                  )
            )

            SELECT identity,
                   original_name,
                   language,
                   name_type,
                   source_country,
                   source_group,
                   source_field,
                   0

            FROM grouped

            WHERE identity_rank = 1

            ORDER BY language_rank, identity

            LIMIT :limit
        """, parameters).fetchall()

    return [
        {
            "identity": decode_identity(row[0]),
            "encoded_identity": row[0],
            "matched_name": row[1],
            "matched_name_language": row[2],
            "requested_language": language,
            "exact_language": row[2] == language,
            "name_type": row[3],
            "source_country": row[4],
            "source_group": row[5],
            "source_field": row[6],
            "match_type": (
                "exact", "prefix", "substring"
            )[row[7]],
            "name_generated": False,
            "name_independently_verified": False,
            "region_assignment_verified": False,
            "navigation_verified": False,
            "public_release_approved": False
        }

        for row in rows
    ]


def identity_names(db, identity, limit=100):

    from atlas_unified_registry import encode_identity

    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid result limit")

    encoded = encode_identity(identity)

    rows = db.execute("""
        SELECT DISTINCT
               original_name,
               language,
               name_type,
               source_field

        FROM geographic_names

        WHERE identity = ?

        ORDER BY language,
                 name_type,
                 original_name,
                 source_field

        LIMIT ?
    """, (encoded, limit + 1)).fetchall()

    return {
        "identity": identity,
        "names": [
            {
                "name": row[0],
                "language": row[1],
                "name_type": row[2],
                "source_field": row[3]
            }
            for row in rows[:limit]
        ],
        "more_names_available": len(rows) > limit,
        "name_generated": False,
        "public_release_approved": False
    }
