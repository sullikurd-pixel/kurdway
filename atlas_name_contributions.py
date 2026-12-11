"""Moderated, source-preserving geographic name contributions.

This is a storage layer, not a public authentication boundary.
Actor identity must come from a trusted server-side session.
"""

import hashlib
import json
import re
import sqlite3
import unicodedata
import uuid

from datetime import datetime, timezone

from atlas_historical_names import (
    valid_object_id,
    valid_reference
)

from atlas_name_registry import (
    detect_script,
    LANGUAGE_PATTERN
)

from atlas_sorani_engine import (
    safe_display_value
)

REGIONS = frozenset({
    "ir", "iq", "tr", "sy"
})

NAME_TYPES = frozenset({
    "primary",
    "alternative",
    "historical",
    "local"
})

ACTOR_PATTERN = re.compile(
    r"^[A-Za-z0-9_-]{1,128}$"
)

MAX_PENDING_PER_ACTOR = 50


def now_utc():

    return datetime.now(
        timezone.utc
    ).isoformat()


def valid_actor(actor_id):

    return (
        isinstance(actor_id, str)
        and ACTOR_PATTERN.fullmatch(
            actor_id
        ) is not None
    )


def require_actor(actor_id):

    if not valid_actor(actor_id):
        raise ValueError("Invalid actor identity")


def safe_text(value, max_length=512):

    return (
        isinstance(value, str)
        and len(value) <= max_length
        and safe_display_value(value)
        and not any(
            unicodedata.category(c) == "Cf"
            and c not in "\u200c\u200d"
            for c in value
        )
    )


def initialize(db):

    if db.in_transaction:
        raise RuntimeError(
            "Initialization requires idle connection"
        )

    with db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS
            kw_name_contributions_v1(
                id TEXT PRIMARY KEY,
                fingerprint TEXT NOT NULL,
                object_id TEXT NOT NULL,
                region TEXT NOT NULL,
                name TEXT NOT NULL,
                language TEXT NOT NULL,
                script TEXT NOT NULL,
                name_type TEXT NOT NULL,
                source_title TEXT NOT NULL,
                source_reference TEXT NOT NULL,
                contributor_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL
                    CHECK(status IN (
                        'pending',
                        'approved',
                        'rejected',
                        'withdrawn'
                    )),
                reviewed_by TEXT,
                reviewed_at TEXT,
                review_note TEXT
            )
        """)

        db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            kw_name_contribution_unique
            ON kw_name_contributions_v1(
                fingerprint, contributor_id
            )
            WHERE status IN (
                'pending', 'approved'
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            kw_name_contribution_actor
            ON kw_name_contributions_v1(
                contributor_id, status
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            kw_name_contribution_object
            ON kw_name_contributions_v1(
                object_id, region, status
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS
            kw_name_contribution_events_v1(
                id INTEGER PRIMARY KEY,
                contribution_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_time TEXT NOT NULL,
                note TEXT
            )
        """)


def add_event(
    db,
    contribution_id,
    actor_id,
    event_type,
    note=None
):

    db.execute("""
        INSERT INTO kw_name_contribution_events_v1(
            contribution_id,
            actor_id,
            event_type,
            event_time,
            note
        )
        VALUES (?,?,?,?,?)
    """, (
        contribution_id,
        actor_id,
        event_type,
        now_utc(),
        note
    ))


def get_contribution(db, contribution_id):

    cursor = db.execute("""
        SELECT *
        FROM kw_name_contributions_v1
        WHERE id=?
    """, (contribution_id,))

    row = cursor.fetchone()

    if row is None:
        return None

    result = dict(zip(
        [item[0] for item in cursor.description],
        row
    ))

    return {
        **result,
        "independently_verified": False,
        "generated": False,
        "navigation_verified": False,
        "published": False
    }


def submit(
    db,
    *,
    actor_id,
    object_id,
    region,
    name,
    language,
    name_type,
    source_title,
    source_reference,
    object_exists
):

    require_actor(actor_id)

    if not valid_object_id(object_id):
        raise ValueError("Invalid object identity")

    if not isinstance(region, str) or region not in REGIONS:
        raise ValueError("Invalid region")

    if not safe_text(name):
        raise ValueError("Invalid name")

    if not isinstance(language, str):
        raise ValueError("Invalid language")

    language = language.lower()

    if (
        len(language) > 35
        or not LANGUAGE_PATTERN.fullmatch(
            language
        )
    ):
        raise ValueError("Invalid language")

    if (
        not isinstance(name_type, str)
        or name_type not in NAME_TYPES
    ):
        raise ValueError("Invalid name type")

    if not safe_text(source_title):
        raise ValueError("Invalid source title")

    if not valid_reference(source_reference):
        raise ValueError("Invalid source reference")

    if not callable(object_exists):
        raise ValueError("Missing catalogue validator")

    if not object_exists(object_id, region):
        raise ValueError("Unknown geographic object")

    name = name.strip()

    payload = [
        object_id,
        region,
        unicodedata.normalize(
            "NFC", name
        ).casefold(),
        language,
        name_type,
        source_reference
    ]

    fingerprint = hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()

    contribution_id = uuid.uuid4().hex

    if db.in_transaction:
        raise RuntimeError(
            "Submission requires idle connection"
        )

    db.execute("BEGIN IMMEDIATE")

    try:

        existing = db.execute("""
            SELECT id
            FROM kw_name_contributions_v1
            WHERE fingerprint=?
              AND contributor_id=?
              AND status IN (
                  'pending', 'approved'
              )
        """, (
            fingerprint,
            actor_id
        )).fetchone()

        if existing:

            db.commit()
            return get_contribution(
                db, existing[0]
            )

        pending = db.execute("""
            SELECT COUNT(*)
            FROM kw_name_contributions_v1
            WHERE contributor_id=?
              AND status='pending'
        """, (
            actor_id,
        )).fetchone()[0]

        if pending >= MAX_PENDING_PER_ACTOR:

            raise ValueError(
                "Pending contribution limit reached"
            )

        db.execute("""
            INSERT INTO kw_name_contributions_v1(
                id,
                fingerprint,
                object_id,
                region,
                name,
                language,
                script,
                name_type,
                source_title,
                source_reference,
                contributor_id,
                created_at,
                status
            )
            VALUES (
                ?,?,?,?,?,?,?,?,?,?,?,?,'pending'
            )
        """, (
            contribution_id,
            fingerprint,
            object_id,
            region,
            name,
            language,
            detect_script(name),
            name_type,
            source_title.strip(),
            source_reference,
            actor_id,
            now_utc()
        ))

        add_event(
            db,
            contribution_id,
            actor_id,
            "submitted"
        )

        db.commit()

    except BaseException:

        db.rollback()
        raise

    return get_contribution(
        db, contribution_id
    )


def moderate(
    db,
    *,
    contribution_id,
    actor_id,
    decision,
    note,
    can_moderate
):

    require_actor(actor_id)

    if (
        not callable(can_moderate)
        or not can_moderate(actor_id)
    ):
        raise PermissionError(
            "Moderator permission required"
        )

    if decision not in (
        "approved", "rejected"
    ):
        raise ValueError(
            "Invalid moderation decision"
        )

    if not safe_text(note, 1000):
        raise ValueError(
            "Review note required"
        )

    if db.in_transaction:
        raise RuntimeError(
            "Moderation requires idle connection"
        )

    db.execute("BEGIN IMMEDIATE")

    try:

        row = get_contribution(
            db, contribution_id
        )

        if row is None:
            raise LookupError(
                "Contribution not found"
            )

        if row["contributor_id"] == actor_id:

            raise PermissionError(
                "Self-approval is prohibited"
            )

        if row["status"] != "pending":

            raise ValueError(
                "Contribution already reviewed"
            )

        cursor = db.execute("""
            UPDATE kw_name_contributions_v1
            SET status=?,
                reviewed_by=?,
                reviewed_at=?,
                review_note=?
            WHERE id=?
              AND status='pending'
        """, (
            decision,
            actor_id,
            now_utc(),
            note,
            contribution_id
        ))

        if cursor.rowcount != 1:

            raise RuntimeError(
                "Concurrent moderation conflict"
            )

        add_event(
            db,
            contribution_id,
            actor_id,
            decision,
            note
        )

        db.commit()

    except BaseException:

        db.rollback()
        raise

    return get_contribution(
        db, contribution_id
    )


def withdraw(
    db,
    *,
    contribution_id,
    actor_id
):

    require_actor(actor_id)

    if db.in_transaction:
        raise RuntimeError(
            "Withdrawal requires idle connection"
        )

    db.execute("BEGIN IMMEDIATE")

    try:

        cursor = db.execute("""
            UPDATE kw_name_contributions_v1
            SET status='withdrawn'
            WHERE id=?
              AND contributor_id=?
              AND status='pending'
        """, (
            contribution_id,
            actor_id
        ))

        if cursor.rowcount != 1:

            raise PermissionError(
                "Withdrawal not permitted"
            )

        add_event(
            db,
            contribution_id,
            actor_id,
            "withdrawn"
        )

        db.commit()

    except BaseException:

        db.rollback()
        raise

    return get_contribution(
        db, contribution_id
    )


def approved_for_object(
    db,
    object_id,
    region,
    limit=20
):

    if not valid_object_id(object_id):
        raise ValueError("Invalid object identity")

    if not isinstance(region, str) or region not in REGIONS:
        raise ValueError("Invalid region")

    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid result limit")

    rows = db.execute("""
        SELECT
            id,
            object_id,
            region,
            name,
            language,
            script,
            name_type,
            source_title,
            source_reference,
            status
        FROM kw_name_contributions_v1
        WHERE object_id=?
          AND region=?
          AND status='approved'
        ORDER BY created_at,id
        LIMIT ?
    """, (
        object_id,
        region,
        limit
    ))

    fields = [
        item[0]
        for item in rows.description
    ]

    return tuple({
        **dict(zip(fields, row)),
        "independently_verified": False,
        "generated": False,
        "navigation_verified": False,
        "published": False
    } for row in rows)
