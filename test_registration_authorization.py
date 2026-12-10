import hashlib
import secrets
import sqlite3

from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

import pytest

from passkey_identity import IdentityBridge

from registration_authorization import (
    RegistrationAuthorization
)


@pytest.fixture
def env(tmp_path):

    def connect():

        conn = sqlite3.connect(
            tmp_path / "authorization.sqlite3",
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
            [
                (1, "user", 0),
                (2, "user", 0),
                (3, "admin", 0),
                (4, "user", 1)
            ]
        )

    bridge = IdentityBridge(connect)
    bridge.initialize()

    bridge.ensure_identity(1)
    bridge.ensure_identity(2)

    first = secrets.token_urlsafe(32)
    second = secrets.token_urlsafe(32)
    another = secrets.token_urlsafe(32)

    valid = {
        first: 1,
        second: 2,
        another: 1
    }

    service = RegistrationAuthorization(
        connect, valid.get
    )

    service.initialize()

    return service, connect, valid, first, second, another


def test_valid_grant(env):

    service, _, _, first, _, _ = env

    grant = service.issue(first)

    assert service.consume(grant, first) == 1


def test_single_use(env):

    service, _, _, first, _, _ = env

    grant = service.issue(first)

    assert service.consume(grant, first) == 1

    assert service.consume(grant, first) is None


def test_unknown_session(env):

    service, *_ = env

    with pytest.raises(PermissionError):

        service.issue(secrets.token_urlsafe(32))


def test_cross_account(env):

    service, _, _, first, second, _ = env

    grant = service.issue(first)

    assert service.consume(grant, second) is None

    assert service.consume(grant, first) == 1


def test_same_account_different_session(env):

    service, _, _, first, _, another = env

    grant = service.issue(first)

    assert service.consume(grant, another) is None

    assert service.consume(grant, first) == 1


def test_expired_grant(env):

    service, connect, _, first, _, _ = env

    grant = service.issue(first)

    with closing(connect()) as conn, conn:

        conn.execute("""
            UPDATE passkey_registration_grants
            SET expires=0
        """)

    assert service.consume(grant, first) is None


def test_logout_invalidates_grant(env):

    service, _, valid, first, _, _ = env

    grant = service.issue(first)

    del valid[first]

    assert service.consume(grant, first) is None


def test_grant_rotation(env):

    service, _, _, first, _, _ = env

    old = service.issue(first)
    new = service.issue(first)

    assert old != new

    assert service.consume(old, first) is None

    assert service.consume(new, first) == 1


def test_token_hash_storage(env):

    service, connect, _, first, _, _ = env

    grant = service.issue(first)

    with closing(connect()) as conn:

        row = conn.execute("""
            SELECT grant_hash, session_hash
            FROM passkey_registration_grants
        """).fetchone()

    assert row == (
        hashlib.sha256(grant.encode()).hexdigest(),
        hashlib.sha256(first.encode()).hexdigest()
    )


@pytest.mark.parametrize(
    "user_id",
    [3, 4, 999]
)
def test_unavailable_accounts(env, user_id):

    service, _, valid, *_ = env

    token = secrets.token_urlsafe(32)

    valid[token] = user_id

    with pytest.raises(PermissionError):

        service.issue(token)


def test_block_then_unblock(env):

    service, connect, _, first, _, _ = env

    grant = service.issue(first)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    assert service.consume(grant, first) is None


def test_role_change_then_restore(env):

    service, connect, _, first, _, _ = env

    grant = service.issue(first)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET role='admin' WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET role='user' WHERE id=1"
        )

    assert service.consume(grant, first) is None


def test_account_isolation(env):

    service, connect, _, first, second, _ = env

    first_grant = service.issue(first)
    second_grant = service.issue(second)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    assert service.consume(first_grant, first) is None

    assert service.consume(second_grant, second) == 2


def test_account_deletion(env):

    service, connect, _, first, _, _ = env

    grant = service.issue(first)

    with closing(connect()) as conn, conn:

        conn.execute("DELETE FROM users WHERE id=1")

        conn.execute(
            "INSERT INTO users VALUES(1,'user',0)"
        )

    bridge = IdentityBridge(connect)

    bridge.ensure_identity(1)

    assert service.consume(grant, first) is None


def test_concurrent_single_use(env):

    service, _, _, first, _, _ = env

    grant = service.issue(first)

    def consume(_):

        return service.consume(grant, first)

    with ThreadPoolExecutor(max_workers=8) as pool:

        results = list(pool.map(consume, range(64)))

    assert results.count(1) == 1

    assert results.count(None) == 63


def test_shared_database_authorization(env):

    service, connect, valid, first, _, _ = env

    another = RegistrationAuthorization(
        connect, valid.get
    )

    another.initialize()

    grant = service.issue(first)

    assert another.consume(grant, first) == 1

    assert service.consume(grant, first) is None


def test_per_account_capacity(env):

    service, _, valid, first, _, _ = env

    service.issue(first)

    for _ in range(4):

        token = secrets.token_urlsafe(32)

        valid[token] = 1

        service.issue(token)

    token = secrets.token_urlsafe(32)

    valid[token] = 1

    with pytest.raises(PermissionError):

        service.issue(token)


@pytest.mark.parametrize(
    "token",
    [None, 123, "", "x"*31, "x"*257, "ø"*43]
)
def test_invalid_token(env, token):

    service, *_ = env

    with pytest.raises(ValueError):

        service.issue(token)


def test_database_integrity(env):

    service, connect, _, first, _, _ = env

    grant = service.issue(first)

    assert service.consume(grant, first) == 1

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"
