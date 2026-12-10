import base64
import hashlib
import json
import secrets
import struct
import tempfile

from pathlib import Path

import cbor2

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from webauthn import (
    verify_registration_response,
    verify_authentication_response
)

from webauthn.helpers.exceptions import (
    InvalidRegistrationResponse,
    InvalidAuthenticationResponse
)

from passkey_challenge import ChallengeStore
from passkey_storage import CredentialStore


RP = "localhost"
ORIGIN = "http://localhost:8793"
USER = "synthetic-test-user"
BINDING = secrets.token_urlsafe(32)


def b64(data):
    return base64.urlsafe_b64encode(
        data
    ).rstrip(b"=").decode("ascii")


def client_data(kind, challenge, origin=ORIGIN):
    return json.dumps({
        "type": kind,
        "challenge": b64(challenge),
        "origin": origin,
        "crossOrigin": False
    }).encode()


def must_reject(action, exception_type):
    try:
        action()
    except exception_type:
        return
    raise RuntimeError("Invalid response was accepted")


with tempfile.TemporaryDirectory() as folder:

    store = CredentialStore(
        Path(folder) / "test.sqlite3"
    )

    challenges = ChallengeStore()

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

    authenticator_data = (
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
        "authData": authenticator_data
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

    store.register(
        USER,
        verified.credential_id,
        verified.credential_public_key,
        verified.sign_count
    )

    print("CRYPTOGRAPHIC REGISTRATION PASS")
    print("VERIFIED PUBLIC KEY STORAGE PASS")

    must_reject(
        lambda: verify_registration_response(
            credential=registration,
            expected_challenge=secrets.token_bytes(32),
            expected_rp_id=RP,
            expected_origin=ORIGIN,
            require_user_verification=True
        ),
        InvalidRegistrationResponse
    )

    print("WRONG REGISTRATION CHALLENGE REJECTED")

    assert challenges.consume(
        identifier, "registration", BINDING
    ) is None

    print("REGISTRATION REPLAY REJECTED")

    identifier, challenge = challenges.issue(
        "authentication", BINDING
    )

    client = client_data(
        "webauthn.get", challenge
    )

    auth_data = (
        rp_hash
        + bytes([0x05])
        + struct.pack(">I", 1)
    )

    message = (
        auth_data
        + hashlib.sha256(client).digest()
    )

    signature = key.sign(
        message,
        ec.ECDSA(hashes.SHA256())
    )

    authentication = {
        "id": b64(credential_id),
        "rawId": b64(credential_id),
        "type": "public-key",
        "response": {
            "clientDataJSON": b64(client),
            "authenticatorData": b64(auth_data),
            "signature": b64(signature)
        }
    }

    expected = challenges.consume(
        identifier, "authentication", BINDING
    )

    assert expected == challenge

    saved = store.get(USER, credential_id)

    assert saved is not None

    def verify(
        credential=authentication,
        expected_origin=ORIGIN,
        expected_rp=RP,
        expected_challenge=expected
    ):
        return verify_authentication_response(
            credential=credential,
            expected_challenge=expected_challenge,
            expected_rp_id=expected_rp,
            expected_origin=expected_origin,
            credential_public_key=saved["public_key"],
            credential_current_sign_count=saved["sign_count"],
            require_user_verification=True
        )

    result = verify()

    assert result.new_sign_count == 1

    assert store.update_counter(
        USER,
        credential_id,
        saved["sign_count"],
        result.new_sign_count
    )

    print("VALID ECDSA AUTHENTICATION PASS")
    print("ATOMIC SIGNATURE COUNTER UPDATE PASS")

    must_reject(
        lambda: verify(
            expected_origin="https://invalid.example"
        ),
        InvalidAuthenticationResponse
    )

    print("WRONG ORIGIN REJECTED")

    must_reject(
        lambda: verify(
            expected_rp="invalid.example"
        ),
        InvalidAuthenticationResponse
    )

    print("WRONG RP ID REJECTED")

    must_reject(
        lambda: verify(
            expected_challenge=secrets.token_bytes(32)
        ),
        InvalidAuthenticationResponse
    )

    print("WRONG AUTHENTICATION CHALLENGE REJECTED")

    other_key = ec.generate_private_key(
        ec.SECP256R1()
    )

    forged_signature = other_key.sign(
        message,
        ec.ECDSA(hashes.SHA256())
    )

    tampered = {
        **authentication,
        "response": {
            **authentication["response"],
            "signature": b64(forged_signature)
        }
    }

    must_reject(
        lambda: verify(credential=tampered),
        InvalidAuthenticationResponse
    )

    print("WRONG SIGNING KEY REJECTED")

    assert challenges.consume(
        identifier, "authentication", BINDING
    ) is None

    print("AUTHENTICATION REPLAY REJECTED")

    assert store.get(
        "different-user", credential_id
    ) is None

    print("CROSS-ACCOUNT CREDENTIAL REJECTED")

    assert store.revoke(USER, credential_id)

    assert store.get(USER, credential_id) is None

    print("REVOKED CREDENTIAL REJECTED BY STORAGE")

print("CRYPTOGRAPHIC LAB COMPLETE")
