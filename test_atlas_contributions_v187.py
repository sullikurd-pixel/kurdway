"""Contribution validation and moderation tests."""

import sqlite3

import pytest

from atlas_name_contributions import (
    initialize,
    submit,
    moderate,
    withdraw,
    approved_for_object,
    get_contribution,
    MAX_PENDING_PER_ACTOR
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize(connection)

    yield connection

    connection.close()


def proposal(db, **overrides):

    values = {
        "actor_id": "member_1",
        "object_id": "node/123",
        "region": "iq",
        "name": "هەولێر",
        "language": "ckb",
        "name_type": "alternative",
        "source_title": "Test archive",
        "source_reference": "ARCHIVE:TEST-1",
        "object_exists": lambda ident, region: (
            ident == "node/123"
            and region == "iq"
        )
    }

    values.update(overrides)

    return submit(db, **values)


def review(db, ident, **overrides):

    values = {
        "contribution_id": ident,
        "actor_id": "moderator_1",
        "decision": "approved",
        "note": "Source reviewed",
        "can_moderate": lambda actor: (
            actor == "moderator_1"
        )
    }

    values.update(overrides)

    return moderate(db, **values)


def test_pending_by_default(db):

    row = proposal(db)

    assert row["status"] == "pending"
    assert row["published"] is False
    assert row["independently_verified"] is False


def test_pending_not_approved(db):

    proposal(db)

    assert not approved_for_object(
        db, "node/123", "iq"
    )


def test_authorized_moderation(db):

    row = proposal(db)

    result = review(db, row["id"])

    assert result["status"] == "approved"
    assert result["published"] is False
    assert result["navigation_verified"] is False


def test_unauthorized_moderation(db):

    row = proposal(db)

    with pytest.raises(PermissionError):

        review(
            db, row["id"],
            actor_id="member_2"
        )

    assert get_contribution(
        db, row["id"]
    )["status"] == "pending"


def test_self_approval_blocked(db):

    row = proposal(db)

    with pytest.raises(PermissionError):

        review(
            db, row["id"],
            actor_id="member_1",
            can_moderate=lambda actor: True
        )


def test_rejected_not_approved(db):

    row = proposal(db)

    review(
        db, row["id"],
        decision="rejected"
    )

    assert not approved_for_object(
        db, "node/123", "iq"
    )


def test_double_review_blocked(db):

    row = proposal(db)

    review(db, row["id"])

    with pytest.raises(ValueError):

        review(db, row["id"])


def test_duplicate_submission(db):

    first = proposal(db)
    second = proposal(db)

    assert first["id"] == second["id"]


def test_distinct_contributors_preserved(db):

    first = proposal(db)

    second = proposal(
        db, actor_id="member_2"
    )

    assert first["id"] != second["id"]


def test_withdraw_own_contribution(db):

    row = proposal(db)

    result = withdraw(
        db,
        contribution_id=row["id"],
        actor_id="member_1"
    )

    assert result["status"] == "withdrawn"


def test_withdraw_other_contribution(db):

    row = proposal(db)

    with pytest.raises(PermissionError):

        withdraw(
            db,
            contribution_id=row["id"],
            actor_id="member_2"
        )


def test_approved_cannot_be_withdrawn(db):

    row = proposal(db)

    review(db, row["id"])

    with pytest.raises(PermissionError):

        withdraw(
            db,
            contribution_id=row["id"],
            actor_id="member_1"
        )


def test_public_candidate_excludes_actor_ids(db):

    row = proposal(db)

    review(db, row["id"])

    result = approved_for_object(
        db, "node/123", "iq"
    )[0]

    assert "contributor_id" not in result
    assert "reviewed_by" not in result
    assert "review_note" not in result
    assert result["published"] is False


def test_original_name_preserved(db):

    row = proposal(
        db, name="ھەولێر"
    )

    assert row["name"] == "ھەولێر"


def test_script_does_not_infer_language(db):

    row = proposal(
        db,
        name="Hewlêr",
        language="ku"
    )

    assert row["language"] == "ku"
    assert row["script"] == "latin"


def test_audit_history(db):

    row = proposal(db)

    review(db, row["id"])

    events = db.execute("""
        SELECT event_type
        FROM kw_name_contribution_events_v1
        WHERE contribution_id=?
        ORDER BY id
    """, (row["id"],)).fetchall()

    assert events == [
        ("submitted",),
        ("approved",)
    ]


@pytest.mark.parametrize("overrides", [
    {"name": ""},
    {"name": "bad\x00name"},
    {"name": "name\u202e"},
    {"name": "x" * 513},
    {"language": "invalid_language"},
    {"region": "unknown"},
    {"object_id": "node/999"},
    {"object_id": "invalid"},
    {"name_type": "unknown"},
    {"source_title": ""},
    {"source_reference": "javascript:alert(1)"},
    {"actor_id": ""},
    {"actor_id": "bad\nactor"},
    {"object_exists": None},
])
def test_invalid_submissions(db, overrides):

    with pytest.raises(ValueError):

        proposal(db, **overrides)

    assert db.execute("""
        SELECT COUNT(*)
        FROM kw_name_contributions_v1
    """).fetchone()[0] == 0


def test_pending_limit(db):

    for index in range(MAX_PENDING_PER_ACTOR):

        proposal(
            db,
            name=f"Test name {index}"
        )

    with pytest.raises(ValueError):

        proposal(
            db,
            name="Additional name"
        )


def test_transaction_rolls_back(
    db, monkeypatch
):

    import atlas_name_contributions

    def interrupted_event(*args, **kwargs):

        raise RuntimeError(
            "Simulated storage failure"
        )

    monkeypatch.setattr(
        atlas_name_contributions,
        "add_event",
        interrupted_event
    )

    with pytest.raises(RuntimeError):

        proposal(db)

    assert db.execute("""
        SELECT COUNT(*)
        FROM kw_name_contributions_v1
    """).fetchone()[0] == 0


def test_parameterized_sql(db):

    row = proposal(
        db,
        name="Test'); DROP TABLE names; --"
    )

    assert row["status"] == "pending"

    assert get_contribution(
        db, row["id"]
    ) is not None


def test_region_isolation(db):

    row = proposal(db)

    review(db, row["id"])

    assert not approved_for_object(
        db, "node/123", "ir"
    )


def test_database_reopen(tmp_path):

    path = tmp_path / "contributions.sqlite3"

    with sqlite3.connect(path) as connection:

        initialize(connection)

        row = proposal(connection)

    connection.close()

    with sqlite3.connect(path) as connection:

        initialize(connection)

        result = get_contribution(
            connection, row["id"]
        )

        assert result["status"] == "pending"

    connection.close()
