import secrets
import sqlite3
import tempfile

from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

from passkey_identity import IdentityBridge
from passkey_challenge import ChallengeStore
from passkey_sessions import PasskeySessions


with tempfile.TemporaryDirectory() as folder:

    path = Path(folder) / "integration.sqlite3"

    def connect():

        conn = sqlite3.connect(path, timeout=10)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    with closing(connect()) as conn, conn:

        conn.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                blocked INTEGER NOT NULL DEFAULT 0
            )
        """)

        conn.executemany(
            "INSERT INTO users VALUES(?,?,?)",
            [(1, "user", 0), (2, "user", 0)]
        )

    identity = IdentityBridge(connect)
    identity.initialize()

    sessions = PasskeySessions(connect)
    sessions.initialize()
    sessions.initialize_sessions()

    challenges = ChallengeStore()

    handle = identity.ensure_identity(1)
    other_handle = identity.ensure_identity(2)

    assert handle != other_handle
    assert identity.resolve_identity(handle) == 1

    print("INTEGRATED IDENTITY PASS")

    credential = secrets.token_bytes(32)

    sessions.register_verified(
        handle,
        credential,
        b"synthetic-test-public-key"
    )

    assert sessions.get_active(
        handle, credential
    ) is not None

    assert sessions.get_active(
        other_handle, credential
    ) is None

    print("ACCOUNT-BOUND STORAGE PASS")

    binding = secrets.token_urlsafe(32)

    identifier, challenge = challenges.issue(
        "authentication", binding
    )

    assert challenges.consume(
        identifier,
        "authentication",
        "wrong-binding"
    ) is None

    print("SESSION BINDING PASS")

    assert challenges.consume(
        identifier,
        "registration",
        binding
    ) is None

    print("CHALLENGE PURPOSE PROTECTION PASS")

    # Simulated trusted verification boundary.
    # This test does not verify a cryptographic signature.

    def complete(_):

        consumed = challenges.consume(
            identifier,
            "authentication",
            binding
        )

        if consumed is None:
            return None

        assert consumed == challenge

        return sessions.issue_verified(
            handle,
            credential,
            0, 0,
            False, False
        )

    with ThreadPoolExecutor(max_workers=8) as pool:

        attempts = list(
            pool.map(complete, range(64))
        )

    tokens = [
        token for token in attempts
        if token is not None
    ]

    assert len(tokens) == 1

    token = tokens[0]

    assert sessions.resolve_session(token) == 1

    print("ZERO COUNTER REPLAY PROTECTION PASS")
    print("64 CONCURRENT ATTEMPTS: ONE SESSION PASS")

    assert complete(None) is None

    print("REPLAY REJECTED")

    with closing(connect()) as conn, conn:

        count = conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0]

        assert count == 1

    print("SINGLE SESSION INTEGRITY PASS")

    assert sessions.revoke(handle, credential)

    assert sessions.resolve_session(token) is None

    print("REVOKED SESSION REJECTED")

    second_credential = secrets.token_bytes(32)

    sessions.register_verified(
        handle,
        second_credential,
        b"another-synthetic-public-key"
    )

    second_token = sessions.issue_verified(
        handle, second_credential,
        0, 1, False, False
    )

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    assert sessions.resolve_session(
        second_token
    ) is None

    assert identity.resolve_identity(handle) is None

    print("BLOCKED ACCOUNT REJECTED")

    with closing(connect()) as conn, conn:

        conn.execute(
            "DELETE FROM users WHERE id=1"
        )

        conn.execute(
            "INSERT INTO users VALUES(1,'user',0)"
        )

    replacement = identity.ensure_identity(1)

    assert replacement != handle

    assert sessions.resolve_session(
        second_token
    ) is None

    assert sessions.get_active(
        replacement, second_credential
    ) is None

    print("ACCOUNT RECREATION ISOLATION PASS")

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"

    print("DATABASE INTEGRITY PASS")

print("INTEGRATED IDENTITY LAB COMPLETE")
