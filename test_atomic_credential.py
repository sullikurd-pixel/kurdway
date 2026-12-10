import sqlite3

from contextlib import closing

import pytest

from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions


@pytest.fixture
def env(tmp_path):

    def connect():

        conn = sqlite3.connect(
            tmp_path / "atomic.sqlite3",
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

        conn.execute(
            "INSERT INTO users VALUES(1,'user',0)"
        )

    identity = IdentityBridge(connect)
    identity.initialize()

    store = PasskeySessions(connect)
    store.initialize()
    store.initialize_sessions()

    handle = identity.ensure_identity(1)

    store.register_verified(
        handle,
        b"credential",
        b"original-key"
    )

    return store, connect, handle


def issue(env, key, expected=0, new=1):

    store, _, handle = env

    return store.issue_verified(
        handle,
        b"credential",
        expected,
        new,
        False,
        False,
        expected_public_key=key
    )


def test_correct_verified_key(env):

    store, _, _ = env

    token = issue(env, b"original-key")

    assert store.resolve_session(token) == 1


def test_wrong_verified_key(env):

    with pytest.raises(PermissionError):

        issue(env, b"wrong-key")


def test_key_replaced_after_verification(env):

    store, connect, handle = env

    saved = store.get_active(handle, b"credential")

    with closing(connect()) as conn, conn:

        conn.execute("""
            UPDATE account_passkeys
            SET public_key=?
            WHERE credential_id=?
        """, (b"replacement-key", b"credential"))

    with pytest.raises(PermissionError):

        issue(env, saved["public_key"])

    assert store.get_active(
        handle, b"credential"
    )["sign_count"] == 0

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0


def test_failed_key_check_preserves_session(env):

    store, _, handle = env

    token = issue(env, b"original-key")

    with pytest.raises(PermissionError):

        issue(env, b"wrong-key", 1, 2)

    assert store.resolve_session(token) == 1

    assert store.get_active(
        handle, b"credential"
    )["sign_count"] == 1


def test_revoked_key_rejected(env):

    store, _, handle = env

    assert store.revoke(handle, b"credential")

    with pytest.raises(PermissionError):

        issue(env, b"original-key")


def test_blocked_account_rejected(env):

    _, connect, _ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    with pytest.raises(PermissionError):

        issue(env, b"original-key")


@pytest.mark.parametrize(
    "key", ["key", 123, b"", b"x"*8193]
)
def test_invalid_verified_key(env, key):

    with pytest.raises(ValueError):

        issue(env, key)


def test_database_integrity(env):

    _, connect, _ = env

    issue(env, b"original-key")

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"
