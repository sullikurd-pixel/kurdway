import sqlite3

from contextlib import closing

import pytest

from account_security_epoch import AccountSecurityEpoch
from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions
from shared_challenge import SharedChallengeStore


@pytest.fixture
def env(tmp_path):

    def connect():

        conn = sqlite3.connect(
            tmp_path / "integrated.sqlite3",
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

    epochs = AccountSecurityEpoch(connect)
    epochs.initialize()

    sessions = PasskeySessions(connect)
    sessions.initialize()
    sessions.initialize_sessions()

    challenges = SharedChallengeStore(connect)
    challenges.initialize()

    handle = identity.ensure_identity(1)
    other = identity.ensure_identity(2)

    sessions.register_verified(
        handle, b"credential", b"verified-key"
    )

    return connect, epochs, sessions, challenges, handle, other


def proof(env):

    _, _, _, challenges, handle, _ = env

    identifier, challenge = challenges.issue(
        handle, "authentication", "session-binding"
    )

    result = challenges.consume_with_epoch(
        identifier,
        handle,
        "authentication",
        "session-binding"
    )

    assert result is not None
    assert result[0] == challenge

    return result[1]


def session(env, epoch, key=b"verified-key"):

    _, _, sessions, _, handle, _ = env

    return sessions.issue_verified(
        handle,
        b"credential",
        0,
        1,
        False,
        False,
        expected_public_key=key,
        expected_epoch=epoch
    )


def block_unblock(env):

    connect, *_ = env

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )


def test_valid_integrated_authentication(env):

    _, _, sessions, _, _, _ = env

    token = session(env, proof(env))

    assert sessions.resolve_session(token) == 1


def test_stale_verified_proof_rejected(env):

    epoch = proof(env)

    block_unblock(env)

    with pytest.raises(PermissionError):
        session(env, epoch)


def test_role_change_rejects_old_proof(env):

    connect, *_ = env

    epoch = proof(env)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET role='admin' WHERE id=1"
        )

        conn.execute(
            "UPDATE users SET role='user' WHERE id=1"
        )

    with pytest.raises(PermissionError):
        session(env, epoch)


def test_new_authentication_after_unblock(env):

    _, _, sessions, _, _, _ = env

    previous = proof(env)

    block_unblock(env)

    current = proof(env)

    assert current > previous

    token = session(env, current)

    assert sessions.resolve_session(token) == 1


def test_key_and_epoch_both_required(env):

    epoch = proof(env)

    with pytest.raises(PermissionError):
        session(env, epoch, b"wrong-key")

    with pytest.raises(ValueError):
        session(env, epoch, None)


def test_other_account_change_isolated(env):

    connect, _, sessions, _, _, _ = env

    epoch = proof(env)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=2"
        )

    token = session(env, epoch)

    assert sessions.resolve_session(token) == 1


def test_pending_challenge_revoked(env):

    _, _, _, challenges, handle, _ = env

    identifier, _ = challenges.issue(
        handle, "authentication", "binding"
    )

    block_unblock(env)

    assert challenges.consume_with_epoch(
        identifier,
        handle,
        "authentication",
        "binding"
    ) is None


def test_challenge_single_use(env):

    _, _, _, challenges, handle, _ = env

    identifier, challenge = challenges.issue(
        handle, "authentication", "binding"
    )

    result = challenges.consume_with_epoch(
        identifier,
        handle,
        "authentication",
        "binding"
    )

    assert result == (challenge, 1)

    assert challenges.consume_with_epoch(
        identifier,
        handle,
        "authentication",
        "binding"
    ) is None


def test_stale_proof_creates_no_session(env):

    connect, _, sessions, _, handle, _ = env

    epoch = proof(env)

    block_unblock(env)

    with pytest.raises(PermissionError):
        session(env, epoch)

    assert sessions.get_active(
        handle, b"credential"
    )["sign_count"] == 0

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0


def test_database_integrity(env):

    connect, *_ = env

    session(env, proof(env))

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"
