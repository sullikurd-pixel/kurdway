import secrets
import sqlite3

from contextlib import closing

import pytest

from passkey_identity import IdentityBridge
from passkey_vault import AccountCredentialVault


@pytest.fixture
def env(tmp_path):

    def connect():
        return sqlite3.connect(tmp_path / "vault.sqlite3")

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

    vault = AccountCredentialVault(connect)
    vault.initialize()

    return vault, bridge, connect


def test_registration(env):

    vault, bridge, _ = env
    handle = bridge.ensure_identity(1)

    vault.register_verified(handle, b"id", b"key")

    assert vault.get_active(handle, b"id")["public_key"] == b"key"


def test_account_isolation(env):

    vault, bridge, _ = env
    one = bridge.ensure_identity(1)
    two = bridge.ensure_identity(2)

    vault.register_verified(one, b"id", b"key")

    assert vault.get_active(two, b"id") is None
    assert not vault.revoke(two, b"id")


def test_duplicate_credential(env):

    vault, bridge, _ = env
    one = bridge.ensure_identity(1)
    two = bridge.ensure_identity(2)

    vault.register_verified(one, b"id", b"key")

    with pytest.raises(sqlite3.IntegrityError):
        vault.register_verified(two, b"id", b"key")


def test_revocation(env):

    vault, bridge, _ = env
    handle = bridge.ensure_identity(1)

    vault.register_verified(handle, b"id", b"key")

    assert vault.revoke(handle, b"id")
    assert not vault.revoke(handle, b"id")
    assert vault.get_active(handle, b"id") is None


def test_revoked_duplicate_rejected(env):

    vault, bridge, _ = env
    handle = bridge.ensure_identity(1)

    vault.register_verified(handle, b"id", b"key")
    vault.revoke(handle, b"id")

    with pytest.raises(sqlite3.IntegrityError):
        vault.register_verified(handle, b"id", b"key")


def test_unknown_identity(env):

    vault, _, _ = env

    with pytest.raises(PermissionError):
        vault.register_verified(
            secrets.token_bytes(32), b"id", b"key"
        )


@pytest.mark.parametrize(
    "change", ["blocked", "admin"]
)
def test_account_status(env, change):

    vault, bridge, connect = env
    handle = bridge.ensure_identity(1)

    vault.register_verified(handle, b"id", b"key")

    with closing(connect()) as conn, conn:

        if change == "blocked":
            conn.execute("UPDATE users SET blocked=1 WHERE id=1")
        else:
            conn.execute("UPDATE users SET role='admin' WHERE id=1")

    assert vault.get_active(handle, b"id") is None

    with pytest.raises(PermissionError):
        vault.register_verified(handle, b"new", b"key")


def test_deleted_account_and_id_reuse(env):

    vault, bridge, connect = env
    old = bridge.ensure_identity(1)

    vault.register_verified(old, b"id", b"key")

    with closing(connect()) as conn:

        conn.execute("PRAGMA foreign_keys=ON")

        with conn:

            conn.execute("DELETE FROM users WHERE id=1")

            conn.execute(
                "INSERT INTO users VALUES(1,'user',0)"
            )

            assert conn.execute(
                "SELECT COUNT(*) FROM account_passkeys"
            ).fetchone()[0] == 0

    new = bridge.ensure_identity(1)

    assert new != old
    assert vault.get_active(new, b"id") is None
    assert vault.get_active(old, b"id") is None


def test_backup_state(env):

    vault, bridge, _ = env
    handle = bridge.ensure_identity(1)

    vault.register_verified(
        handle, b"id", b"key",
        backup_eligible=True, backed_up=True
    )

    row = vault.get_active(handle, b"id")

    assert row["backup_eligible"] == 1
    assert row["backed_up"] == 1


def test_invalid_backup_state(env):

    vault, bridge, _ = env

    with pytest.raises(ValueError):
        vault.register_verified(
            bridge.ensure_identity(1), b"id", b"key",
            backed_up=True
        )


@pytest.mark.parametrize("handle", [
    None, "identity", b"", b"x"*31, b"x"*33
])
def test_invalid_identity(env, handle):

    vault, _, _ = env

    with pytest.raises(ValueError):
        vault.register_verified(handle, b"id", b"key")


@pytest.mark.parametrize("key", [
    None, "", b"", b"x"*8193
])
def test_invalid_key(env, key):

    vault, bridge, _ = env

    with pytest.raises(ValueError):
        vault.register_verified(
            bridge.ensure_identity(1), b"id", key
        )


def test_credential_limit(env):

    vault, bridge, _ = env
    handle = bridge.ensure_identity(1)

    for i in range(20):

        vault.register_verified(
            handle, i.to_bytes(2, "big"), b"key"
        )

    with pytest.raises(RuntimeError):
        vault.register_verified(handle, b"extra", b"key")


def test_database_foreign_keys(env):

    vault, _, _ = env

    with closing(vault._connect()) as conn, conn:

        with pytest.raises(sqlite3.IntegrityError):

            conn.execute("""
                INSERT INTO account_passkeys
                VALUES(?,?,?,?,?,?,?,?)
            """, (
                b"id", secrets.token_bytes(32),
                b"key", 0, 0, 0, 1, None
            ))
