import sqlite3

from contextlib import closing

import pytest

from passkey_identity import IdentityBridge
from account_security_epoch import AccountSecurityEpoch


@pytest.fixture
def env(tmp_path):

    def connect():

        conn = sqlite3.connect(
            tmp_path / "epoch.sqlite3",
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

    identity = IdentityBridge(connect)
    identity.initialize()

    handle = identity.ensure_identity(1)

    epochs = AccountSecurityEpoch(connect)
    epochs.initialize()

    other = identity.ensure_identity(2)

    return epochs, connect, identity, handle, other


def require(env, handle, expected):

    epochs, connect, _, _, _ = env

    with closing(connect()) as conn, conn:

        conn.execute("BEGIN IMMEDIATE")

        return epochs.require_current(
            conn, handle, expected
        )


def test_existing_identity(env):

    epochs, _, _, handle, _ = env

    assert epochs.snapshot(handle) == 1


def test_new_identity(env):

    epochs, _, _, _, other = env

    assert epochs.snapshot(other) == 1


def test_valid_generation(env):

    _, _, _, handle, _ = env

    assert require(env, handle, 1)


def test_blocked_account(env):

    epochs, connect, _, handle, _ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    with pytest.raises(PermissionError):
        epochs.snapshot(handle)


def test_block_unblock_invalidates_old_generation(env):

    epochs, connect, _, handle, _ = env

    previous = epochs.snapshot(handle)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    assert epochs.snapshot(handle) == previous + 2

    with pytest.raises(PermissionError):
        require(env, handle, previous)


def test_role_change_invalidates_old_generation(env):

    epochs, connect, _, handle, _ = env

    previous = epochs.snapshot(handle)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET role='admin' WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET role='user' WHERE id=1"
        )

    assert epochs.snapshot(handle) == previous + 2

    with pytest.raises(PermissionError):
        require(env, handle, previous)


def test_other_account_isolation(env):

    epochs, connect, _, _, other = env

    previous = epochs.snapshot(other)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    assert epochs.snapshot(other) == previous


def test_unchanged_status(env):

    epochs, connect, _, handle, _ = env

    previous = epochs.snapshot(handle)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    assert epochs.snapshot(handle) == previous


def test_transaction_rollback(env):

    epochs, connect, _, handle, _ = env

    previous = epochs.snapshot(handle)

    with closing(connect()) as conn:

        conn.execute("BEGIN IMMEDIATE")

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.rollback()

    assert epochs.snapshot(handle) == previous


def test_recreated_account(env):

    epochs, connect, identity, handle, _ = env

    with closing(connect()) as conn, conn:

        conn.execute("DELETE FROM users WHERE id=1")

        conn.execute(
            "INSERT INTO users VALUES(1,'user',0)"
        )

    replacement = identity.ensure_identity(1)

    assert replacement != handle

    assert epochs.snapshot(replacement) == 1

    with pytest.raises(PermissionError):
        epochs.snapshot(handle)


def test_independent_database_connections(env):

    epochs, connect, _, handle, _ = env

    another = AccountSecurityEpoch(connect)

    assert another.snapshot(handle) == epochs.snapshot(handle)


def test_initialization_idempotent(env):

    epochs, connect, _, handle, _ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    previous = epochs.snapshot(handle)

    epochs.initialize()
    epochs.initialize()

    assert epochs.snapshot(handle) == previous


def test_transaction_required(env):

    epochs, connect, _, handle, _ = env

    with closing(connect()) as conn:

        with pytest.raises(RuntimeError):

            epochs.require_current(
                conn, handle, 1
            )


def test_new_generation_accepted(env):

    epochs, connect, _, handle, _ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    current = epochs.snapshot(handle)

    assert require(env, handle, current)


@pytest.mark.parametrize(
    "handle", [None, "", b"", b"x"*31, b"x"*33]
)
def test_invalid_handle(env, handle):

    epochs, *_ = env

    with pytest.raises(ValueError):
        epochs.snapshot(handle)


@pytest.mark.parametrize(
    "generation", [None, True, 0, -1, "1", 1.5]
)
def test_invalid_generation(env, generation):

    _, _, _, handle, _ = env

    with pytest.raises(ValueError):
        require(env, handle, generation)


def test_database_integrity(env):

    _, connect, _, _, _ = env

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"
