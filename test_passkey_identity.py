import secrets
import sqlite3

from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

import pytest

from passkey_identity import IdentityBridge


@pytest.fixture
def environment(tmp_path):

    path = tmp_path / "identity-test.sqlite3"

    def connect():

        conn = sqlite3.connect(path, timeout=10)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    with closing(connect()) as conn, conn:

        conn.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL,
                blocked INTEGER NOT NULL DEFAULT 0
            )
        """)

        conn.executemany("""
            INSERT INTO users(id,email,role,blocked)
            VALUES (?, ?, ?, ?)
        """, [
            (1, "one@example.com", "user", 0),
            (2, "two@example.com", "user", 0),
            (3, "admin@example.com", "admin", 0),
            (4, "blocked@example.com", "user", 1)
        ])

    bridge = IdentityBridge(connect)

    bridge.initialize()

    return bridge, connect


def test_handle_length(environment):

    bridge, _ = environment

    assert len(bridge.ensure_identity(1)) == 32


def test_handle_binary(environment):

    bridge, _ = environment

    assert isinstance(bridge.ensure_identity(1), bytes)


def test_stable_identity(environment):

    bridge, _ = environment

    assert bridge.ensure_identity(1) == \
        bridge.ensure_identity(1)


def test_unique_users(environment):

    bridge, _ = environment

    assert bridge.ensure_identity(1) != \
        bridge.ensure_identity(2)


def test_resolve_identity(environment):

    bridge, _ = environment

    assert bridge.resolve_identity(
        bridge.ensure_identity(1)
    ) == 1


def test_unknown_handle(environment):

    bridge, _ = environment

    assert bridge.resolve_identity(
        secrets.token_bytes(32)
    ) is None


def test_no_email_in_identity(environment):

    bridge, _ = environment

    handle = bridge.ensure_identity(1)

    assert b"one@example.com" not in handle


@pytest.mark.parametrize("user_id", [3, 4, 999])
def test_unavailable_accounts(environment, user_id):

    bridge, _ = environment

    with pytest.raises(PermissionError):

        bridge.ensure_identity(user_id)


@pytest.mark.parametrize(
    "user_id", [0, -1, True, None, "1", 2**63]
)
def test_invalid_account_id(environment, user_id):

    bridge, _ = environment

    with pytest.raises(ValueError):

        bridge.ensure_identity(user_id)


@pytest.mark.parametrize(
    "handle", [None, "", b"", b"x" * 31, b"x" * 33]
)
def test_invalid_handle(environment, handle):

    bridge, _ = environment

    assert bridge.resolve_identity(handle) is None


def test_blocked_account_rejected(environment):

    bridge, connect = environment

    handle = bridge.ensure_identity(1)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    assert bridge.resolve_identity(handle) is None

    with pytest.raises(PermissionError):

        bridge.ensure_identity(1)


def test_admin_role_change_rejected(environment):

    bridge, connect = environment

    handle = bridge.ensure_identity(1)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET role='admin' WHERE id=1"
        )

    assert bridge.resolve_identity(handle) is None


def test_deleted_account_rejected(environment):

    bridge, connect = environment

    handle = bridge.ensure_identity(1)

    with closing(connect()) as conn, conn:

        conn.execute("DELETE FROM users WHERE id=1")

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_identities"
        ).fetchone()[0] == 0

    assert bridge.resolve_identity(handle) is None


def test_concurrent_identity_creation(environment):

    bridge, _ = environment

    def create(_):

        return bridge.ensure_identity(1)

    with ThreadPoolExecutor(max_workers=8) as pool:

        handles = list(pool.map(create, range(32)))

    assert len(set(handles)) == 1


def test_persistent_identity(environment):

    bridge, connect = environment

    handle = bridge.ensure_identity(1)

    second = IdentityBridge(connect)

    second.initialize()

    assert second.ensure_identity(1) == handle


def test_duplicate_handle_database_protection(environment):

    bridge, connect = environment

    handle = bridge.ensure_identity(1)

    with closing(connect()) as conn, conn:

        with pytest.raises(sqlite3.IntegrityError):

            conn.execute("""
                INSERT INTO passkey_identities(
                    user_id,user_handle
                ) VALUES (?,?)
            """, (2, handle))


def test_orphan_identity_rejected(environment):

    bridge, connect = environment

    with closing(connect()) as conn, conn:

        with pytest.raises(sqlite3.IntegrityError):

            conn.execute("""
                INSERT INTO passkey_identities(
                    user_id,user_handle
                ) VALUES (?,?)
            """, (999, secrets.token_bytes(32)))
