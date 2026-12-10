import base64
import hashlib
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

from webauthn import (
    verify_registration_response,
    verify_authentication_response
)

from webauthn.helpers.exceptions import (
    InvalidAuthenticationResponse,
    InvalidRegistrationResponse
)

from passkey_identity import IdentityBridge
from passkey_challenge import ChallengeStore
from passkey_sessions import PasskeySessions


RP = "localhost"
ORIGIN = "http://localhost:8793"

BINDING = secrets.token_urlsafe(32)


def b64(data):

    return base64.urlsafe_b64encode(
        data
    ).rstrip(b"=").decode("ascii")


def client_data(
    kind, challenge, origin=ORIGIN, cross_origin=False
):

    return json.dumps({
        "type": kind,
        "challenge": b64(challenge),
        "origin": origin,
        "crossOrigin": cross_origin
    }).encode()


def reject(action):

    try:

        action()

    except (
        PermissionError,
        InvalidAuthenticationResponse,
        InvalidRegistrationResponse
    ):

        return

    raise RuntimeError("Invalid authentication accepted")


with tempfile.TemporaryDirectory() as folder:

    path = Path(folder) / "integrated-crypto.sqlite3"

    def connect():

        conn = sqlite3.connect(path, timeout=10)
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

    challenges = ChallengeStore()

    handle = identity.ensure_identity(1)
    other_handle = identity.ensure_identity(2)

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

    identifier, challenge = challenges.issue(
        "registration", BINDING
    )

    client = client_data(
        "webauthn.create", challenge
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
        "id": b64(credential_id),
        "rawId": b64(credential_id),
        "type": "public-key",
        "response": {
            "clientDataJSON": b64(client),
            "attestationObject": b64(attestation)
        }
    }

    expected = challenges.consume(
        identifier, "registration", BINDING
    )

    assert expected == challenge

    verified = verify_registration_response(
        credential=registration,
        expected_challenge=expected,
        expected_rp_id=RP,
        expected_origin=ORIGIN,
        require_user_verification=True
    )

    assert verified.credential_id == credential_id

    sessions.register_verified(
        handle,
        verified.credential_id,
        verified.credential_public_key,
        verified.sign_count
    )

    print("INTEGRATED VERIFIED REGISTRATION PASS")

    assert sessions.get_active(
        handle, credential_id
    ) is not None

    print("ACCOUNT-BOUND PUBLIC KEY PASS")

    def create_assertion(
        counter=0,
        signing_key=key,
        origin=ORIGIN,
        rp=RP,
        flags=0x05,
        user_handle=handle,
        cross_origin=False
    ):

        identifier, challenge = challenges.issue(
            "authentication", BINDING
        )

        client = client_data(
            "webauthn.get",
            challenge,
            origin,
            cross_origin
        )

        auth_data = (
            hashlib.sha256(rp.encode()).digest()
            + bytes([flags])
            + struct.pack(">I", counter)
        )

        signature = signing_key.sign(
            auth_data + hashlib.sha256(client).digest(),
            ec.ECDSA(hashes.SHA256())
        )

        response = {
            "id": b64(credential_id),
            "rawId": b64(credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(client),
                "authenticatorData": b64(auth_data),
                "signature": b64(signature),
                "userHandle": b64(user_handle)
            }
        }

        return identifier, response

    def authenticate(
        identifier, response,
        owner=handle, binding=BINDING
    ):

        expected = challenges.consume(
            identifier,
            "authentication",
            binding
        )

        if expected is None:

            raise PermissionError("Challenge unavailable")

        if response["id"] != b64(credential_id):

            raise PermissionError("Invalid credential")

        if response["rawId"] != b64(credential_id):

            raise PermissionError("Invalid raw credential")

        if response["response"]["userHandle"] != b64(owner):

            raise PermissionError("Invalid user identity")

        encoded = response["response"]["clientDataJSON"]

        decoded = base64.urlsafe_b64decode(
            encoded + "=" * (-len(encoded) % 4)
        )

        client = json.loads(decoded)

        if client.get("crossOrigin") is not False:

            raise PermissionError("Cross-origin authentication")

        saved = sessions.get_active(
            owner, credential_id
        )

        if saved is None:

            raise PermissionError("Credential unavailable")

        result = verify_authentication_response(
            credential=response,
            expected_challenge=expected,
            expected_rp_id=RP,
            expected_origin=ORIGIN,
            credential_public_key=saved["public_key"],
            credential_current_sign_count=saved["sign_count"],
            require_user_verification=True
        )

        if result.credential_id != credential_id:

            raise PermissionError("Credential mismatch")

        return sessions.issue_verified(
            owner,
            result.credential_id,
            saved["sign_count"],
            result.new_sign_count,
            False,
            False
        )

    identifier, response = create_assertion()

    token = authenticate(identifier, response)

    assert sessions.resolve_session(token) == 1

    print("INTEGRATED ECDSA AUTHENTICATION PASS")
    print("VERIFIED SESSION ISSUANCE PASS")

    reject(
        lambda: authenticate(identifier, response)
    )

    print("ZERO COUNTER REPLAY REJECTED")

    identifier, response = create_assertion()

    def attempt(_):

        try:

            return authenticate(identifier, response)

        except PermissionError:

            return None

    with ThreadPoolExecutor(max_workers=8) as pool:

        attempts = list(pool.map(attempt, range(64)))

    valid = [item for item in attempts if item]

    assert len(valid) == 1

    token = valid[0]

    assert sessions.resolve_session(token) == 1

    print("64 CRYPTOGRAPHIC ATTEMPTS: ONE SESSION PASS")

    other_key = ec.generate_private_key(ec.SECP256R1())

    identifier, response = create_assertion(
        signing_key=other_key
    )

    reject(
        lambda: authenticate(identifier, response)
    )

    print("INVALID SIGNATURE REJECTED")

    identifier, response = create_assertion(
        origin="https://invalid.example"
    )

    reject(
        lambda: authenticate(identifier, response)
    )

    print("WRONG ORIGIN REJECTED")

    identifier, response = create_assertion(
        rp="invalid.example"
    )

    reject(
        lambda: authenticate(identifier, response)
    )

    print("WRONG RP ID REJECTED")

    identifier, response = create_assertion(
        flags=0x01
    )

    reject(
        lambda: authenticate(identifier, response)
    )

    print("MISSING USER VERIFICATION REJECTED")

    identifier, response = create_assertion(
        cross_origin=True
    )

    reject(
        lambda: authenticate(identifier, response)
    )

    print("CROSS-ORIGIN AUTHENTICATION REJECTED")

    identifier, response = create_assertion(
        user_handle=other_handle
    )

    reject(
        lambda: authenticate(identifier, response)
    )

    print("WRONG USER HANDLE REJECTED")

    identifier, response = create_assertion(
        user_handle=other_handle
    )

    reject(
        lambda: authenticate(
            identifier, response, owner=other_handle
        )
    )

    print("CROSS-ACCOUNT AUTHENTICATION REJECTED")

    identifier, response = create_assertion()

    response["rawId"] = b64(secrets.token_bytes(32))

    reject(
        lambda: authenticate(identifier, response)
    )

    print("MISMATCHED CREDENTIAL ID REJECTED")

    identifier, response = create_assertion()

    reject(
        lambda: authenticate(
            identifier, response, binding="wrong-binding"
        )
    )

    print("WRONG SESSION BINDING REJECTED")

    with closing(connect()) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM passkey_sessions"
        ).fetchone()[0] == 1

    assert sessions.resolve_session(token) == 1

    print("FAILED AUTHENTICATION SESSION INTEGRITY PASS")

    identifier, response = create_assertion(counter=1)

    new_token = authenticate(identifier, response)

    assert sessions.resolve_session(token) is None
    assert sessions.resolve_session(new_token) == 1

    assert sessions.get_active(
        handle, credential_id
    )["sign_count"] == 1

    print("ATOMIC COUNTER AND SESSION ROTATION PASS")

    identifier, response = create_assertion(counter=0)

    reject(
        lambda: authenticate(identifier, response)
    )

    print("SIGNATURE COUNTER ROLLBACK REJECTED")

    assert sessions.revoke(handle, credential_id)

    assert sessions.resolve_session(new_token) is None

    identifier, response = create_assertion(counter=2)

    reject(
        lambda: authenticate(identifier, response)
    )

    print("REVOKED CREDENTIAL AUTHENTICATION REJECTED")

    with closing(connect()) as conn:

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA quick_check"
        ).fetchone()[0] == "ok"

    print("DATABASE INTEGRITY PASS")

print("KURDWAY INTEGRATED CRYPTO LAB COMPLETE")
