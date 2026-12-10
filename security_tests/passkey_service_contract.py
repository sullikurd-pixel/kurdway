import secrets
import sqlite3
import tempfile

from pathlib import Path
from contextlib import closing

from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions
from passkey_challenge import ChallengeStore

from passkey_service import PasskeyService, encode, decode


def reject(action):

    try:

        action()

    except (ValueError, PermissionError):

        return

    raise RuntimeError("Invalid operation accepted")


with tempfile.TemporaryDirectory() as folder:

    database = Path(folder) / "service.sqlite3"

    def connect():

        conn = sqlite3.connect(database, timeout=10)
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

    identity = IdentityBridge(connect)
    identity.initialize()

    sessions = PasskeySessions(connect)
    sessions.initialize()
    sessions.initialize_sessions()

    challenges = ChallengeStore()

    service = PasskeyService(
        identity,
        sessions,
        challenges,
        "http://localhost:8793"
    )

    binding = secrets.token_urlsafe(32)
    other_binding = secrets.token_urlsafe(32)

    handle = identity.ensure_identity(1)
    other = identity.ensure_identity(2)

    identifier, options = service.begin_registration(
        1, binding
    )

    assert decode(options["user"]["id"]) == handle
    assert options["rp"]["id"] == "localhost"

    assert options["authenticatorSelection"][
        "userVerification"
    ] == "required"

    assert options["authenticatorSelection"][
        "residentKey"
    ] == "required"

    print("REGISTRATION OPTIONS PASS")
    print("PSEUDONYMOUS ACCOUNT IDENTITY PASS")
    print("REQUIRED USER VERIFICATION PASS")
    print("DISCOVERABLE PASSKEY OPTIONS PASS")

    reject(lambda: service.begin_registration(3, binding))
    reject(lambda: service.begin_registration(4, binding))
    reject(lambda: service.begin_registration(999, binding))

    print("UNAVAILABLE ACCOUNTS REJECTED")

    reject(lambda: service.finish_registration(
        2, binding, identifier, {}
    ))

    reject(lambda: service.finish_registration(
        1, other_binding, identifier, {}
    ))

    print("REGISTRATION ACCOUNT BINDING PASS")
    print("REGISTRATION SESSION BINDING PASS")

    expected = challenges.consume(
        identifier,
        "registration",
        service._binding(handle, binding)
    )

    assert expected == decode(options["challenge"])

    print("REGISTRATION CHALLENGE INTEGRITY PASS")

    identifier, options = service.begin_authentication(
        handle, binding
    )

    assert options["rpId"] == "localhost"
    assert options["userVerification"] == "required"

    print("AUTHENTICATION OPTIONS PASS")

    reject(lambda: service.finish_authentication(
        other, binding, identifier, {}
    ))

    reject(lambda: service.finish_authentication(
        handle, other_binding, identifier, {}
    ))

    print("AUTHENTICATION ACCOUNT BINDING PASS")
    print("AUTHENTICATION SESSION BINDING PASS")

    expected = challenges.consume(
        identifier,
        "authentication",
        service._binding(handle, binding)
    )

    assert expected == decode(options["challenge"])

    assert challenges.consume(
        identifier,
        "authentication",
        service._binding(handle, binding)
    ) is None

    print("AUTHENTICATION REPLAY PROTECTION PASS")

    for invalid in ("", "a=", "../", "a b", None):

        reject(lambda: decode(invalid))

    assert decode(encode(handle)) == handle

    print("STRICT BINARY ENCODING PASS")

    reject(lambda: PasskeyService(
        identity,
        sessions,
        challenges,
        "https://invalid.example"
    ))

    print("DEVELOPMENT ORIGIN RESTRICTION PASS")

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM account_passkeys"
        ).fetchone()[0] == 0

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

    print("NO UNVERIFIED CREDENTIALS OR SESSIONS PASS")

print("KURDWAY SERVICE CONTRACT COMPLETE")
