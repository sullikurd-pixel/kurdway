import hashlib
import time
from member_registration_guard import MemberRegistrationGuard
import json
import secrets
import sqlite3
import struct
import tempfile

from contextlib import closing
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import cbor2

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from webauthn.helpers.exceptions import (
    InvalidRegistrationResponse,
    InvalidAuthenticationResponse
)

from passkey_identity import IdentityBridge
from passkey_sessions import PasskeySessions
from shared_challenge import SharedChallengeStore
from account_security_epoch import AccountSecurityEpoch
from unittest.mock import patch
import passkey_service as service_module
from passkey_service import PasskeyService, encode, decode


ORIGIN = "http://localhost:8793"
RP = "localhost"


def reject(action):

    try:
        action()
    except (
        PermissionError,
        ValueError,
        InvalidRegistrationResponse,
        InvalidAuthenticationResponse
    ):
        return

    raise RuntimeError("Invalid ceremony accepted")


with tempfile.TemporaryDirectory() as folder:

    database = Path(folder) / "service-e2e.sqlite3"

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
            [(1, "user", 0), (2, "user", 0)]
        )

    identity = IdentityBridge(connect)
    identity.initialize()

    sessions = PasskeySessions(connect)
    sessions.initialize()
    sessions.initialize_sessions()

    epochs = AccountSecurityEpoch(connect)
    epochs.initialize()

    challenges = SharedChallengeStore(connect)
    challenges.initialize()

    service = PasskeyService(
        identity,
        sessions,
        challenges,
        ORIGIN
    )

    handle = identity.ensure_identity(1)
    other = identity.ensure_identity(2)

    binding = secrets.token_urlsafe(32)

    with closing(connect()) as conn, conn:

        conn.execute('''
            CREATE TABLE customer_sessions(
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                expires INTEGER NOT NULL
            )
        ''')

        conn.execute(
            "INSERT INTO customer_sessions VALUES(?,?,?)",
            (
                MemberRegistrationGuard.digest(binding),
                1,
                int(time.time())+3600
            )
        )

    guard = MemberRegistrationGuard(connect)
    guard.initialize()

    key = ec.generate_private_key(ec.SECP256R1())

    public = key.public_key().public_numbers()

    cose_key = cbor2.dumps({
        1: 2,
        3: -7,
        -1: 1,
        -2: public.x.to_bytes(32, "big"),
        -3: public.y.to_bytes(32, "big")
    })

    credential_id = secrets.token_bytes(32)

    rp_hash = hashlib.sha256(RP.encode()).digest()

    def client_data(
        kind, challenge, origin=ORIGIN,
        cross_origin=False
    ):

        return json.dumps({
            "type": kind,
            "challenge": challenge,
            "origin": origin,
            "crossOrigin": cross_origin
        }).encode()

    identifier, options = service.begin_registration(
        1, binding
    )

    assert decode(options["user"]["id"]) == handle

    client = client_data(
        "webauthn.create",
        options["challenge"]
    )

    auth_data = (
        rp_hash
        + bytes([0x45])
        + struct.pack(">I", 0)
        + bytes(16)
        + struct.pack(">H", len(credential_id))
        + credential_id
        + cose_key
    )

    attestation = cbor2.dumps({
        "fmt": "none",
        "attStmt": {},
        "authData": auth_data
    })

    registration = {
        "id": encode(credential_id),
        "rawId": encode(credential_id),
        "type": "public-key",
        "response": {
            "clientDataJSON": encode(client),
            "attestationObject": encode(attestation)
        }
    }

    reject(lambda: service.finish_registration(
        2, binding, identifier, registration
    ))

    print("CROSS-ACCOUNT REGISTRATION REJECTED")

    registered = service.finish_registration(
        1, binding, identifier, registration
    )

    assert decode(registered) == credential_id

    assert sessions.get_active(
        handle, credential_id
    ) is not None

    print("SERVICE VERIFIED REGISTRATION PASS")

    reject(lambda: service.finish_registration(
        1, binding, identifier, registration
    ))

    print("SERVICE REGISTRATION REPLAY REJECTED")

    def assertion(
        counter=0,
        origin=ORIGIN,
        flags=0x05,
        signing_key=key,
        user_handle=handle,
        cross_origin=False,
        wrong_challenge=False
    ):

        identifier, options = service.begin_authentication(
            handle, binding
        )

        challenge = options["challenge"]

        if wrong_challenge:
            challenge = encode(secrets.token_bytes(32))

        client = client_data(
            "webauthn.get",
            challenge,
            origin,
            cross_origin
        )

        auth_data = (
            rp_hash
            + bytes([flags])
            + struct.pack(">I", counter)
        )

        signature = signing_key.sign(
            auth_data + hashlib.sha256(client).digest(),
            ec.ECDSA(hashes.SHA256())
        )

        credential = {
            "id": encode(credential_id),
            "rawId": encode(credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": encode(client),
                "authenticatorData": encode(auth_data),
                "signature": encode(signature),
                "userHandle": encode(user_handle)
            }
        }

        return identifier, credential

    def finish(identifier, credential):

        return service.finish_authentication(
            handle, binding, identifier, credential
        )

    identifier, credential = assertion()

    token = finish(identifier, credential)

    assert sessions.resolve_session(token) == 1

    print("SERVICE CRYPTOGRAPHIC AUTHENTICATION PASS")
    print("SERVICE VERIFIED SESSION PASS")

    reject(lambda: finish(identifier, credential))

    print("SERVICE ZERO COUNTER REPLAY REJECTED")

    identifier, credential = assertion()

    def concurrent_attempt(_):

        try:
            return finish(identifier, credential)
        except PermissionError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:

        results = list(pool.map(
            concurrent_attempt, range(64)
        ))

    valid = [item for item in results if item]

    assert len(valid) == 1

    token = valid[0]

    assert sessions.resolve_session(token) == 1

    print("SERVICE CONCURRENT REPLAY PROTECTION PASS")

    cases = [
        ("INVALID SIGNATURE", {
            "signing_key": ec.generate_private_key(
                ec.SECP256R1()
            )
        }),
        ("WRONG ORIGIN", {
            "origin": "https://invalid.example"
        }),
        ("WRONG CHALLENGE", {
            "wrong_challenge": True
        }),
        ("MISSING USER VERIFICATION", {
            "flags": 0x01
        }),
        ("WRONG USER HANDLE", {
            "user_handle": other
        }),
        ("CROSS ORIGIN", {
            "cross_origin": True
        })
    ]

    for name, parameters in cases:

        identifier, credential = assertion(**parameters)

        reject(lambda: finish(identifier, credential))

        assert sessions.resolve_session(token) == 1

        print(f"SERVICE {name} REJECTED")

    identifier, credential = assertion()

    credential["rawId"] = encode(
        secrets.token_bytes(32)
    )

    reject(lambda: finish(identifier, credential))

    print("SERVICE CREDENTIAL MISMATCH REJECTED")

    identifier, credential = assertion()

    reject(lambda: service.finish_authentication(
        other, binding, identifier, credential
    ))

    reject(lambda: service.finish_authentication(
        handle, secrets.token_urlsafe(32),
        identifier, credential
    ))

    print("SERVICE ACCOUNT AND SESSION BINDING PASS")

    token = finish(identifier, credential)

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 1

    print("SERVICE SESSION INTEGRITY PASS")

    identifier, credential = assertion(counter=1)

    replacement = finish(identifier, credential)

    assert sessions.resolve_session(token) is None

    assert sessions.resolve_session(replacement) == 1

    assert sessions.get_active(
        handle, credential_id
    )["sign_count"] == 1

    print("SERVICE ATOMIC COUNTER UPDATE PASS")

    identifier, credential = assertion(counter=0)

    reject(lambda: finish(identifier, credential))

    print("SERVICE COUNTER ROLLBACK REJECTED")

    identifier, credential = assertion(counter=2)

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=1 WHERE id=1"
        )

    assert sessions.resolve_session(replacement) is None

    reject(lambda: finish(identifier, credential))

    reject(lambda: service.begin_authentication(
        handle, binding
    ))

    print("SERVICE BLOCKED ACCOUNT PROTECTION PASS")

    with closing(connect()) as conn, conn:

        conn.execute(
            "UPDATE users SET blocked=0 WHERE id=1"
        )

    assert sessions.resolve_session(replacement) is None

    print("SERVICE PERMANENT SESSION REVOCATION PASS")

    identifier, credential = assertion(counter=3)

    new_token = finish(identifier, credential)

    assert sessions.resolve_session(new_token) == 1

    print("SERVICE FRESH AUTHENTICATION PASS")

    # Verify a pending challenge cannot survive blocking
    # and reopening the same account.

    pending_id, pending_credential = assertion(counter=4)

    def change_account(sql_statements):

        with closing(connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            for sql in sql_statements:
                conn.execute(sql)

    change_account((
        "UPDATE users SET blocked=1 WHERE id=1",
        "UPDATE users SET blocked=0 WHERE id=1"
    ))

    reject(lambda: finish(pending_id, pending_credential))

    print("SERVICE PENDING CHALLENGE REVOCATION PASS")

    # Simulate a committed account change after genuine
    # signature verification, before session issuance.

    original_verify = (
        service_module.verify_authentication_response
    )

    def verify_then_block(**kwargs):

        result = original_verify(**kwargs)

        change_account((
            "UPDATE users SET blocked=1 WHERE id=1",
            "UPDATE users SET blocked=0 WHERE id=1"
        ))

        return result

    pending_id, pending_credential = assertion(counter=4)

    with patch.object(
        service_module,
        "verify_authentication_response",
        side_effect=verify_then_block
    ):

        reject(lambda: finish(
            pending_id, pending_credential
        ))

    assert sessions.get_active(
        handle, credential_id
    )["sign_count"] == 3

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0

    print("SERVICE MID-VERIFICATION BLOCK REJECTED")

    def verify_then_change_role(**kwargs):

        result = original_verify(**kwargs)

        change_account((
            "UPDATE users SET role='admin' WHERE id=1",
            "UPDATE users SET role='user' WHERE id=1"
        ))

        return result

    pending_id, pending_credential = assertion(counter=4)

    with patch.object(
        service_module,
        "verify_authentication_response",
        side_effect=verify_then_change_role
    ):

        reject(lambda: finish(
            pending_id, pending_credential
        ))

    assert sessions.get_active(
        handle, credential_id
    )["sign_count"] == 3

    print("SERVICE MID-VERIFICATION ROLE CHANGE REJECTED")

    # A completely new ceremony must still work.

    fresh_id, fresh_credential = assertion(counter=4)

    new_token = finish(fresh_id, fresh_credential)

    assert sessions.resolve_session(new_token) == 1

    print("SERVICE FRESH EPOCH AUTHENTICATION PASS")

    # Different service instances must share challenges.

    second_service = PasskeyService(
        identity,
        PasskeySessions(connect),
        SharedChallengeStore(connect),
        ORIGIN
    )

    pending_id, pending_credential = assertion(counter=5)

    new_token = second_service.finish_authentication(
        handle, binding, pending_id, pending_credential
    )

    assert sessions.resolve_session(new_token) == 1

    reject(lambda: finish(
        pending_id, pending_credential
    ))

    print("SERVICE CROSS-INSTANCE CHALLENGE PASS")

    identifier, credential = assertion(counter=6)

    assert sessions.revoke(handle, credential_id)

    assert sessions.resolve_session(new_token) is None

    reject(lambda: finish(identifier, credential))

    print("SERVICE REVOKED CREDENTIAL REJECTED")

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 0

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"

    print("SERVICE FINAL DATABASE INTEGRITY PASS")

print("KURDWAY SERVICE END-TO-END COMPLETE")
