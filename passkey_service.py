"""Isolated development passkey service.

Not connected to production endpoints or live member data.
Account and binding arguments must be supplied by a
trusted server-side authorization layer.
"""

import base64
import hashlib
import json
import re

from shared_challenge import SharedChallengeStore
from member_registration_guard import MemberRegistrationGuard

from webauthn import (
    generate_registration_options,
    generate_authentication_options,
    verify_registration_response,
    verify_authentication_response,
    options_to_json
)

from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    ResidentKeyRequirement,
    UserVerificationRequirement
)


def encode(value):

    return base64.urlsafe_b64encode(
        value
    ).rstrip(b"=").decode("ascii")


def decode(value, maximum=65536):

    if not isinstance(value, str):

        raise ValueError("Invalid binary encoding")

    if not 1 <= len(value) <= maximum:

        raise ValueError("Invalid binary length")

    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):

        raise ValueError("Invalid binary encoding")

    raw = base64.urlsafe_b64decode(
        value + "=" * (-len(value) % 4)
    )

    if encode(raw) != value:

        raise ValueError("Noncanonical encoding")

    return raw


class PasskeyService:

    def __init__(self, identity, sessions, challenges, origin):

        if not re.fullmatch(
            r"http://localhost:[0-9]{1,5}", origin
        ):

            raise ValueError("Development origin required")

        self.identity = identity
        self.sessions = sessions
        if not isinstance(challenges, SharedChallengeStore):
            raise ValueError("Shared challenge storage required")

        self.challenges = challenges

        self.origin = origin
        self.rp_id = "localhost"

    @staticmethod
    def _binding(handle, session_binding):

        if not isinstance(handle, bytes) or len(handle) != 32:

            raise ValueError("Invalid account identity")

        if not isinstance(session_binding, str):

            raise ValueError("Invalid session binding")

        if not 32 <= len(session_binding) <= 256:

            raise ValueError("Invalid session binding")

        return hashlib.sha256(
            handle + session_binding.encode("utf-8")
        ).hexdigest()

    def _client(self, credential, kind):

        if not isinstance(credential, dict):

            raise ValueError("Invalid credential")

        raw_id = decode(credential["rawId"], 2048)

        if len(raw_id) > 1024:

            raise ValueError("Invalid credential length")

        if credential["id"] != encode(raw_id):

            raise PermissionError("Credential mismatch")

        if credential.get("type") != "public-key":

            raise PermissionError("Invalid credential type")

        response = credential["response"]

        client = json.loads(
            decode(response["clientDataJSON"], 16384)
        )

        if client.get("type") != kind:

            raise PermissionError("Invalid ceremony")

        if client.get("origin") != self.origin:

            raise PermissionError("Invalid origin")

        if client.get("crossOrigin", False) is not False:

            raise PermissionError("Cross-origin ceremony")

        return raw_id

    def begin_registration(self, user_id, session_binding):

        handle = self.identity.ensure_identity(user_id)

        MemberRegistrationGuard(
            self.sessions._connect
        ).authorize(handle, session_binding)

        binding = self._binding(handle, session_binding)

        identifier, challenge = self.challenges.issue(
            handle, "registration", binding
        )

        options = generate_registration_options(
            rp_id=self.rp_id,
            rp_name="KurdWay Development",
            user_id=handle,
            user_name=encode(handle),
            user_display_name="KurdWay Member",
            challenge=challenge,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,
                user_verification=UserVerificationRequirement.REQUIRED
            )
        )

        return identifier, json.loads(
            options_to_json(options)
        )

    def finish_registration(
        self, user_id, session_binding,
        identifier, credential
    ):

        handle = self.identity.ensure_identity(user_id)

        proof = self.challenges.consume_with_epoch(
            identifier,
            handle,
            "registration",
            self._binding(handle, session_binding)
        )

        if proof is None:

            raise PermissionError("Challenge unavailable")

        expected, epoch = proof

        raw_id = self._client(
            credential, "webauthn.create"
        )

        verified = verify_registration_response(
            credential=credential,
            expected_challenge=expected,
            expected_rp_id=self.rp_id,
            expected_origin=self.origin,
            require_user_verification=True
        )

        if verified.credential_id != raw_id:

            raise PermissionError("Credential mismatch")

        self.sessions.register_verified(
            handle,
            verified.credential_id,
            verified.credential_public_key,
            verified.sign_count,
            verified.credential_device_type.value == "multi_device",
            verified.credential_backed_up,
            registration_session=session_binding,
            expected_epoch=epoch
        )

        return encode(verified.credential_id)

    def begin_authentication(
        self, handle, session_binding
    ):

        if self.identity.resolve_identity(handle) is None:

            raise PermissionError("Account unavailable")

        identifier, challenge = self.challenges.issue(
            handle,
            "authentication",
            self._binding(handle, session_binding)
        )

        options = generate_authentication_options(
            rp_id=self.rp_id,
            challenge=challenge,
            user_verification=UserVerificationRequirement.REQUIRED
        )

        return identifier, json.loads(
            options_to_json(options)
        )

    def finish_authentication(
        self, handle, session_binding,
        identifier, credential
    ):

        proof = self.challenges.consume_with_epoch(
            identifier,
            handle,
            "authentication",
            self._binding(handle, session_binding)
        )

        if proof is None:

            raise PermissionError("Challenge unavailable")

        expected, epoch = proof

        raw_id = self._client(
            credential, "webauthn.get"
        )

        supplied_handle = decode(
            credential["response"]["userHandle"], 128
        )

        if supplied_handle != handle:

            raise PermissionError("Account mismatch")

        saved = self.sessions.get_active(
            handle, raw_id
        )

        if saved is None:

            raise PermissionError("Credential unavailable")

        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=expected,
            expected_rp_id=self.rp_id,
            expected_origin=self.origin,
            credential_public_key=saved["public_key"],
            credential_current_sign_count=saved["sign_count"],
            require_user_verification=True
        )

        if verified.credential_id != raw_id:

            raise PermissionError("Credential mismatch")

        return self.sessions.issue_verified(
            handle,
            raw_id,
            saved["sign_count"],
            verified.new_sign_count,
            verified.credential_device_type.value == "multi_device",
            verified.credential_backed_up,
            expected_public_key=saved["public_key"],
            expected_epoch=epoch
        )
