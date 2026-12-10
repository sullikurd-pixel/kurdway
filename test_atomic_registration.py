import secrets
import sqlite3
import time

from contextlib import closing

import pytest

from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions
from account_security_epoch import AccountSecurityEpoch
from member_registration_guard import MemberRegistrationGuard


@pytest.fixture
def env(tmp_path):

    def connect():

        conn = sqlite3.connect(
            tmp_path / "registration.sqlite3",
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
            [(1,"user",0), (2,"user",0)]
        )

        conn.execute("""
            CREATE TABLE customer_sessions(
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                expires INTEGER NOT NULL
            )
        """)

    identity = IdentityBridge(connect)
    identity.initialize()

    epochs = AccountSecurityEpoch(connect)
    epochs.initialize()

    guard = MemberRegistrationGuard(connect)
    guard.initialize()

    sessions = PasskeySessions(connect)
    sessions.initialize()
    sessions.initialize_sessions()

    handle = identity.ensure_identity(1)
    other = identity.ensure_identity(2)

    token = secrets.token_urlsafe(32)

    with closing(connect()) as conn, conn:

        conn.execute(
            "INSERT INTO customer_sessions VALUES(?,?,?)",
            (
                guard.digest(token),
                1,
                int(time.time())+3600
            )
        )

    return connect, epochs, guard, sessions, handle, other, token


def register(env, epoch=1, token=None, owner=None):

    _, _, _, sessions, handle, _, session = env

    sessions.register_verified(
        owner if owner is not None else handle,
        b"credential",
        b"verified-public-key",
        registration_session=token if token is not None else session,
        expected_epoch=epoch
    )


def test_valid_registration(env):

    _, _, guard, sessions, handle, _, token = env

    assert guard.authorize(handle, token) == 1

    register(env)

    assert sessions.get_active(
        handle, b"credential"
    ) is not None


def test_unknown_session(env):

    with pytest.raises(PermissionError):
        register(env, token=secrets.token_urlsafe(32))


def test_cross_account_registration(env):

    _, _, _, _, _, other, _ = env

    with pytest.raises(PermissionError):
        register(env, owner=other)


def test_expired_session(env):

    connect, *_ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE customer_sessions SET expires=0"
        )

    with pytest.raises(PermissionError):
        register(env)


def test_logout_before_registration(env):

    connect, _, guard, _, handle, _, token = env

    assert guard.authorize(handle, token) == 1

    with closing(connect()) as conn, conn:

        conn.execute("DELETE FROM customer_sessions")

    with pytest.raises(PermissionError):
        register(env)


def test_session_rotation(env):

    connect, _, guard, _, handle, _, token = env

    assert guard.authorize(handle, token) == 1

    with closing(connect()) as conn, conn:

        conn.execute("DELETE FROM customer_sessions")

        conn.execute(
            "INSERT INTO customer_sessions VALUES(?,?,?)",
            (
                guard.digest(secrets.token_urlsafe(32)),
                1,
                int(time.time())+3600
            )
        )

    with pytest.raises(PermissionError):
        register(env)


def test_block_unblock(env):

    connect, *_ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    with pytest.raises(PermissionError):
        register(env)


def test_role_change(env):

    connect, *_ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET role='admin' WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET role='user' WHERE id=1"
        )

    with pytest.raises(PermissionError):
        register(env)


def test_stale_epoch(env):

    with pytest.raises(PermissionError):
        register(env, epoch=2)


def test_failed_registration_writes_nothing(env):

    connect, *_ = env

    with pytest.raises(PermissionError):
        register(env, token=secrets.token_urlsafe(32))

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM account_passkeys"
        ).fetchone()[0] == 0


@pytest.mark.parametrize(
    "token", ["", "invalid", "x"*42, "x"*44, "é"*43]
)
def test_invalid_session_format(env, token):

    with pytest.raises(ValueError):
        register(env, token=token)


def test_database_integrity(env):

    connect, *_ = env

    register(env)

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"
