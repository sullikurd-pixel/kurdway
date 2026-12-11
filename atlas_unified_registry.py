"""Compact, private geographic identity registry.

Raw geographic observations remain in their
original source databases.

Identity consolidation does not establish
regional boundaries, geographic accuracy,
accessibility or navigation safety.
"""

import sqlite3
import re

COUNTRY_BITS = {
    "ir": 1,
    "iq": 2,
    "tr": 4,
    "sy": 8
}

SOURCE_BITS = {
    "terrain": 1,
    "settlement_nature": 2,
    "trail": 4
}

TYPE_BITS = {
    "n": 1,
    "w": 2,
    "r": 3
}

IDENTITY_PATTERN = re.compile(
    r"^([nwr])([1-9][0-9]{0,17})$"
)


def encode_identity(identity):

    if not isinstance(identity, str):
        raise ValueError("Invalid identity")

    match = IDENTITY_PATTERN.fullmatch(identity)

    if match is None:
        raise ValueError("Invalid OSM identity")

    kind, number = match.groups()

    number = int(number)

    if number > (2**63 - 4) // 4:
        raise ValueError("OSM identity overflow")

    return number * 4 + TYPE_BITS[kind]


def decode_identity(identity):

    if type(identity) is not int or identity < 5:
        raise ValueError("Invalid encoded identity")

    number, kind = divmod(identity, 4)

    names = {
        1: "n",
        2: "w",
        3: "r"
    }

    if kind not in names or number < 1:
        raise ValueError("Invalid encoded identity")

    result = names[kind] + str(number)

    if encode_identity(result) != identity:
        raise ValueError("Invalid identity range")

    return result


def initialize_registry(db):

    db.executescript("""
        CREATE TABLE geographic_identity (
            identity INTEGER PRIMARY KEY,
            country_mask INTEGER NOT NULL,
            source_mask INTEGER NOT NULL,
            observations INTEGER NOT NULL,

            CHECK(country_mask BETWEEN 1 AND 15),
            CHECK(source_mask BETWEEN 1 AND 7),
            CHECK(observations >= 1)
        );

        CREATE TABLE registry_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)


def import_observations(
    db,
    observations,
    source,
    batch_size=5000
):

    if source not in SOURCE_BITS:
        raise ValueError("Invalid source")

    if type(batch_size) is not int:
        raise ValueError("Invalid batch size")

    if not 1 <= batch_size <= 10000:
        raise ValueError("Invalid batch size")

    sql = """
        INSERT INTO geographic_identity (
            identity,
            country_mask,
            source_mask,
            observations
        )
        VALUES (?, ?, ?, 1)

        ON CONFLICT(identity) DO UPDATE SET

            country_mask =
                geographic_identity.country_mask
                | excluded.country_mask,

            source_mask =
                geographic_identity.source_mask
                | excluded.source_mask,

            observations =
                geographic_identity.observations + 1
    """

    total = 0
    batch = []

    db.execute("SAVEPOINT registry_import")

    try:

        for country, identity in observations:

            if country not in COUNTRY_BITS:
                raise ValueError("Invalid country")

            batch.append((
                encode_identity(identity),
                COUNTRY_BITS[country],
                SOURCE_BITS[source]
            ))

            if len(batch) >= batch_size:

                db.executemany(sql, batch)

                total += len(batch)

                batch.clear()

        if batch:

            db.executemany(sql, batch)

            total += len(batch)

    except BaseException:

        db.execute(
            "ROLLBACK TO registry_import"
        )

        db.execute(
            "RELEASE registry_import"
        )

        raise

    db.execute(
        "RELEASE registry_import"
    )

    return total


def registry_summary(db):

    unique, observations = db.execute("""
        SELECT COUNT(*),
               COALESCE(SUM(observations), 0)
        FROM geographic_identity
    """).fetchone()

    cross_country = db.execute("""
        SELECT COUNT(*)
        FROM geographic_identity
        WHERE country_mask & (country_mask - 1) != 0
    """).fetchone()[0]

    cross_source = db.execute("""
        SELECT COUNT(*)
        FROM geographic_identity
        WHERE source_mask & (source_mask - 1) != 0
    """).fetchone()[0]

    countries = {}

    for country, bit in COUNTRY_BITS.items():

        countries[country] = db.execute("""
            SELECT COUNT(*)
            FROM geographic_identity
            WHERE country_mask & ? != 0
        """, (bit,)).fetchone()[0]

    return {
        "unique_identities": unique,
        "observations": observations,
        "cross_country_identities": cross_country,
        "cross_source_identities": cross_source,
        "country_counts": countries,
        "regional_quota_used": False,
        "coverage_complete": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }
