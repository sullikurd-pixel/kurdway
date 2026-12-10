import hashlib
import secrets
import sqlite3

from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

import pytest

from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions


@pytest.fixture
def env(tmp_path):

    def connect():
        conn = sqlite3.connect(
            tmp_path / "sessions.sqlite3",
            timeout=10
        )
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    with closing(connect()) as conn, conn:

        conn.execute("""
            CREATE TABLE users(
                id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                blocked INTEGER NOT NULL DEFAULT 0
            )
        """)

        conn.executemany(
            "INSERT INTO users VALUES(?,?,?)",
            [(1, "user", 0), (2, "user", 0)]
        )

    bridge = IdentityBridge(connect)
    bridge.initialize()

    sessions = PasskeySessions(connect)
    sessions.initialize()
    sessions.initialize_sessions()

    handle = bridge.ensure_identity(1)

    sessions.register_verified(
        handle, b"credential", b"synthetic-key"
    )

    return sessions, bridge, connect, handle


def issue(env, expected=0, new=1):

    sessions, _, _, handle = env

    return sessions.issue_verified(
        handle, b"credential",
        expected, new, False, False
    )


def test_valid_session(env):

    sessions, _, _, _ = env

    token = issue(env)

    assert sessions.resolve_session(token) == 1


def test_random_token(env):

    token = issue(env)

    assert len(token) == 43


def test_token_stored_as_hash(env):

    _, _, connect, _ = env

    token = issue(env)

    with closing(connect()) as conn:

        stored = conn.execute(
            "SELECT token_hash FROM passkey_sessions"
        ).fetchone()[0]

    assert stored != token

    assert stored == hashlib.sha256(
        token.encode()
    ).hexdigest()


def test_counter_update(env):

    sessions, _, _, handle = env

    issue(env)

    assert sessions.get_active(
        handle, b"credential"
    )["sign_count"] == 1


def test_stale_counter_rejected(env):

    issue(env)

    with pytest.raises(PermissionError):
        issue(env)


def test_session_rotation(env):

    sessions, _, _, _ = env

    first = issue(env)
    second = issue(env, 1, 2)

    assert first != second
    assert sessions.resolve_session(first) is None
    assert sessions.resolve_session(second) == 1


def test_logout(env):

    sessions, _, _, _ = env

    token = issue(env)

    assert sessions.logout(token)
    assert not sessions.logout(token)
    assert sessions.resolve_session(token) is None


def test_expiry(env):

    sessions, _, connect, _ = env

    token = issue(env)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE passkey_sessions SET expires=0"
        )

    assert sessions.resolve_session(token) is None


def test_revoked_credential(env):

    sessions, _, _, handle = env

    token = issue(env)

    assert sessions.revoke(handle, b"credential")
    assert sessions.resolve_session(token) is None

    with pytest.raises(PermissionError):
        issue(env, 1, 2)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE users SET blocked=1 WHERE id=1",
        "UPDATE users SET role='admin' WHERE id=1",
        "DELETE FROM users WHERE id=1"
    ]
)
def test_account_unavailable(env, sql):

    sessions, _, connect, _ = env

    token = issue(env)

    with closing(connect()) as conn, conn:
        conn.execute(sql)

    assert sessions.resolve_session(token) is None

    with pytest.raises(PermissionError):
        issue(env, 1, 2)


def test_cross_account_rejected(env):

    sessions, bridge, _, _ = env

    other = bridge.ensure_identity(2)

    with pytest.raises(PermissionError):

        sessions.issue_verified(
            other, b"credential",
            0, 1, False, False
        )


def test_atomic_rollback(env):

    sessions, _, connect, handle = env

    first = issue(env)

    with closing(connect()) as conn, conn:

        conn.execute("""
            CREATE TRIGGER reject_session
            BEFORE INSERT ON passkey_sessions
            BEGIN
                SELECT RAISE(ABORT, 'test failure');
            END
        """)

    with pytest.raises(sqlite3.IntegrityError):
        issue(env, 1, 2)

    assert sessions.get_active(
        handle, b"credential"
    )["sign_count"] == 1

    assert sessions.resolve_session(first) == 1


def test_concurrent_counter_security(env):

    def attempt(_):

        try:
            return issue(env)

        except PermissionError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:

        tokens = list(pool.map(attempt, range(32)))

    valid = [token for token in tokens if token]

    assert len(valid) == 1


def test_zero_counter_supported(env):

    sessions, _, _, _ = env

    token = issue(env, 0, 0)

    assert sessions.resolve_session(token) == 1


@pytest.mark.parametrize(
    "expected,new",
    [(1, 1), (2, 1), (1, 0)]
)
def test_nonincreasing_counter(env, expected, new):

    with pytest.raises(PermissionError):
        issue(env, expected, new)


def test_changed_backup_eligibility(env):

    sessions, _, _, handle = env

    with pytest.raises(PermissionError):

        sessions.issue_verified(
            handle, b"credential",
            0, 1, True, False
        )


def test_invalid_backup_state(env):

    sessions, _, _, handle = env

    with pytest.raises(ValueError):

        sessions.issue_verified(
            handle, b"credential",
            0, 1, False, True
        )


@pytest.mark.parametrize(
    "token",
    [None, "", 123, "x"*42, "ø"*43]
)
def test_invalid_token(env, token):

    sessions, _, _, _ = env

    assert sessions.resolve_session(token) is None
    assert not sessions.logout(token)


def test_unknown_token(env):

    sessions, _, _, _ = env

    assert sessions.resolve_session(
        secrets.token_urlsafe(32)
    ) is None


def test_deleted_account_id_reuse(env):

    sessions, bridge, connect, old = env

    token = issue(env)

    with closing(connect()) as conn, conn:

        conn.execute("DELETE FROM users WHERE id=1")
        conn.execute("INSERT INTO users VALUES(1,'user',0)")

    new = bridge.ensure_identity(1)

    assert new != old
    assert sessions.resolve_session(token) is None


def test_block_then_unblock_does_not_restore_session(env):

    sessions, _, connect, _ = env

    token = issue(env)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    assert sessions.resolve_session(token) is None

    replacement = issue(env, 1, 2)

    assert sessions.resolve_session(replacement) == 1


def test_role_change_does_not_restore_session(env):

    sessions, _, connect, _ = env

    token = issue(env)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET role='admin' WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET role='user' WHERE id=1"
        )

    assert sessions.resolve_session(token) is None


def test_block_physically_removes_session(env):

    _, _, connect, _ = env

    issue(env)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0


def test_revoke_physically_removes_session(env):

    sessions, _, connect, handle = env

    issue(env)

    assert sessions.revoke(handle, b"credential")

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0


def test_account_block_revokes_all_passkey_sessions(env):

    sessions, _, connect, handle = env

    first = issue(env)

    sessions.register_verified(
        handle,
        b"second-key",
        b"synthetic-public-key"
    )

    second = sessions.issue_verified(
        handle,
        b"second-key",
        0, 1, False, False
    )

    assert sessions.resolve_session(first) == 1
    assert sessions.resolve_session(second) == 1

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0

    assert sessions.resolve_session(first) is None
    assert sessions.resolve_session(second) is None


def test_revocation_isolates_other_accounts(env):

    sessions, bridge, connect, _ = env

    first = issue(env)

    other = bridge.ensure_identity(2)

    sessions.register_verified(
        other,
        b"other-credential",
        b"synthetic-key"
    )

    second = sessions.issue_verified(
        other,
        b"other-credential",
        0, 1, False, False
    )

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    assert sessions.resolve_session(first) is None
    assert sessions.resolve_session(second) == 2


def test_revocation_transaction_rollback(env):

    sessions, _, connect, _ = env

    token = issue(env)

    with closing(connect()) as conn:

        conn.execute("BEGIN IMMEDIATE")

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0

        conn.rollback()

    assert sessions.resolve_session(token) == 1


def test_revocation_initialization_idempotent(env):

    sessions, _, connect, _ = env

    sessions.initialize_sessions()
    sessions.initialize_sessions()

    with closing(connect()) as conn:

        triggers = conn.execute("""
            SELECT COUNT(*)
            FROM sqlite_master
            WHERE type='trigger'
            AND name IN (
                'passkey_account_session_revocation',
                'passkey_credential_session_revocation'
            )
        """).fetchone()[0]

        assert triggers == 2
