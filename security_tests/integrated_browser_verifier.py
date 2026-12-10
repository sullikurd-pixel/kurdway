import sys
import json
import base64

from webauthn import (
    verify_registration_response,
    verify_authentication_response
)


def encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def decode(value):
    return base64.urlsafe_b64decode(
        value + "=" * (-len(value) % 4)
    )


data = json.load(sys.stdin)

common = {
    "credential": data["credential"],
    "expected_challenge": decode(data["challenge"]),
    "expected_rp_id": "localhost",
    "expected_origin": data["origin"],
    "require_user_verification": True
}

if data["operation"] == "registration":

    result = verify_registration_response(**common)

    print(json.dumps({
        "credential_id": encode(result.credential_id),
        "public_key": encode(result.credential_public_key),
        "sign_count": result.sign_count,
        "backup_eligible": result.credential_device_type.value == "multi_device",
        "backed_up": result.credential_backed_up
    }))

elif data["operation"] == "authentication":

    result = verify_authentication_response(
        **common,
        credential_public_key=decode(data["public_key"]),
        credential_current_sign_count=data["sign_count"]
    )

    print(json.dumps({
        "credential_id": encode(result.credential_id),
        "sign_count": result.new_sign_count,
        "backup_eligible": result.credential_device_type.value == "multi_device",
        "backed_up": result.credential_backed_up
    }))

else:
    raise ValueError("Unsupported operation")
