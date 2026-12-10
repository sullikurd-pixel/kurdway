import hashlib
import secrets
import sqlite3

from concurrent.futures import (
    ThreadPoolExecutor, ProcessPoolExecutor
)
from contextlib import closing
from functools import partial
from multiprocessing import get_context

import pytest

from passkey_identity import IdentityBridge
from shared_challenge import SharedChallengeStore


def connect_database(path):

    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def process_consume(args):

    path, identifier, handle, binding = args

    store = SharedChallengeStore(
        partial(connect_database, path)
    )

    return store.consume(
        identifier, handle, "authentication", binding
    )


@pytest.fixture
def env(tmp_path):

    path = tmp_path / "challenge.sqlite3"
    connect = partial(connect_database, path)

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

    identity = IdentityBridge(connect)
    identity.initialize()

    handle = identity.ensure_identity(1)
    other = identity.ensure_identity(2)

    store = SharedChallengeStore(connect)
    store.initialize()

    return store, connect, handle, other, path


def issue(env):

    store, _, handle, _, _ = env

    binding = secrets.token_urlsafe(32)

    identifier, challenge = store.issue(
        handle, "authentication", binding
    )

    return identifier, challenge, binding


def test_single_use(env):

    store, _, handle, _, _ = env
    identifier, challenge, binding = issue(env)

    assert len(challenge) == 32
    assert len(identifier) == 43

    assert store.consume(
        identifier, handle, "authentication", binding
    ) == challenge

    assert store.consume(
        identifier, handle, "authentication", binding
    ) is None


def test_independent_store(env):

    _, connect, handle, _, _ = env
    identifier, challenge, binding = issue(env)

    another = SharedChallengeStore(connect)

    assert another.consume(
        identifier, handle, "authentication", binding
    ) == challenge


def test_cross_account(env):

    store, _, handle, other, _ = env
    identifier, challenge, binding = issue(env)

    assert store.consume(
        identifier, other, "authentication", binding
    ) is None

    assert store.consume(
        identifier, handle, "authentication", binding
    ) == challenge


def test_wrong_purpose(env):

    store, _, handle, _, _ = env
    identifier, challenge, binding = issue(env)

    assert store.consume(
        identifier, handle, "registration", binding
    ) is None

    assert store.consume(
        identifier, handle, "authentication", binding
    ) == challenge


def test_wrong_binding(env):

    store, _, handle, _, _ = env
    identifier, challenge, binding = issue(env)

    assert store.consume(
        identifier, handle, "authentication", "wrong"
    ) is None

    assert store.consume(
        identifier, handle, "authentication", binding
    ) == challenge


def test_expiration(env):

    store, connect, handle, _, _ = env
    identifier, _, binding = issue(env)

    with closing(connect()) as conn, conn:
        conn.execute("""
            UPDATE shared_passkey_challenges SET expires=0
        """)

    assert store.consume(
        identifier, handle, "authentication", binding
    ) is None


def test_block_unblock(env):

    store, connect, handle, _, _ = env
    identifier, _, binding = issue(env)

    with closing(connect()) as conn, conn:
        conn.execute("UPDATE users SET blocked=1 WHERE id=1")
        conn.execute("UPDATE users SET blocked=0 WHERE id=1")

    assert store.consume(
        identifier, handle, "authentication", binding
    ) is None


def test_role_change(env):

    store, connect, handle, _, _ = env
    identifier, _, binding = issue(env)

    with closing(connect()) as conn, conn:
        conn.execute("UPDATE users SET role='admin' WHERE id=1")
        conn.execute("UPDATE users SET role='user' WHERE id=1")

    assert store.consume(
        identifier, handle, "authentication", binding
    ) is None


def test_account_deleted(env):

    store, connect, handle, _, _ = env
    identifier, _, binding = issue(env)

    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM users WHERE id=1")
        conn.execute("INSERT INTO users VALUES(1,'user',0)")

    replacement = IdentityBridge(connect).ensure_identity(1)

    assert replacement != handle

    assert store.consume(
        identifier, replacement, "authentication", binding
    ) is None


def test_blocked_cannot_issue(env):

    store, connect, handle, _, _ = env

    with closing(connect()) as conn, conn:
        conn.execute("UPDATE users SET blocked=1 WHERE id=1")

    with pytest.raises(PermissionError):
        store.issue(handle, "authentication", "binding")


def test_concurrent_threads(env):

    store, _, handle, _, _ = env
    identifier, challenge, binding = issue(env)

    def attempt(_):
        return store.consume(
            identifier, handle, "authentication", binding
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(64)))

    assert results.count(challenge) == 1
    assert results.count(None) == 63


def test_independent_processes(env):

    _, _, handle, _, path = env
    identifier, challenge, binding = issue(env)

    args = (path, identifier, handle, binding)

    with ProcessPoolExecutor(
        max_workers=4,
        mp_context=get_context("spawn")
    ) as pool:
        results = list(pool.map(
            process_consume, [args]*32
        ))

    assert results.count(challenge) == 1
    assert results.count(None) == 31


def test_account_capacity(env):

    store, _, handle, _, _ = env

    for _ in range(10):
        store.issue(handle, "authentication", "binding")

    with pytest.raises(PermissionError):
        store.issue(handle, "authentication", "binding")


def test_global_capacity(env):

    _, connect, handle, other, _ = env
    store = SharedChallengeStore(connect, capacity=1)

    store.issue(handle, "authentication", "binding")

    with pytest.raises(PermissionError):
        store.issue(other, "authentication", "binding")


def test_expired_capacity_reclaimed(env):

    _, connect, handle, other, _ = env
    store = SharedChallengeStore(connect, capacity=1)

    store.issue(handle, "authentication", "binding")

    with closing(connect()) as conn, conn:
        conn.execute("""
            UPDATE shared_passkey_challenges SET expires=0
        """)

    store.issue(other, "authentication", "binding")


def test_hashed_storage(env):

    _, connect, _, _, _ = env
    identifier, _, binding = issue(env)

    with closing(connect()) as conn:
        row = conn.execute("""
            SELECT identifier_hash, binding_hash
            FROM shared_passkey_challenges
        """).fetchone()

    assert row == (
        hashlib.sha256(identifier.encode()).hexdigest(),
        hashlib.sha256(binding.encode()).hexdigest()
    )


@pytest.mark.parametrize(
    "handle", [None, "", b"", b"x"*31, b"x"*33]
)
def test_invalid_handle(env, handle):

    store, *_ = env

    with pytest.raises(ValueError):
        store.issue(handle, "authentication", "binding")


@pytest.mark.parametrize(
    "purpose", [None, "", "login", "admin"]
)
def test_invalid_purpose(env, purpose):

    store, _, handle, _, _ = env

    with pytest.raises(ValueError):
        store.issue(handle, purpose, "binding")


@pytest.mark.parametrize(
    "binding", [None, "", 123, "x"*257]
)
def test_invalid_binding(env, binding):

    store, _, handle, _, _ = env

    with pytest.raises(ValueError):
        store.issue(handle, "authentication", binding)


def test_database_integrity(env):

    store, connect, _, _, _ = env

    store.initialize()

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"
