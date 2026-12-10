"""Development-only atomic passkey session storage.

Only a trusted server-side WebAuthn verification service
may call issue_verified. This module is not an HTTP API.
"""

import hashlib
import secrets
import time

from contextlib import closing

from account_security_epoch import AccountSecurityEpoch
from passkey_storage import CredentialStore
from passkey_vault import AccountCredentialVault


class PasskeySessions(AccountCredentialVault):

    @staticmethod
    def _digest(token):

        return hashlib.sha256(
            token.encode("ascii")
        ).hexdigest()

    def initialize_sessions(self):

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS passkey_sessions (
                    token_hash TEXT PRIMARY KEY NOT NULL,
                    credential_id BLOB NOT NULL
                        REFERENCES account_passkeys(credential_id)
                        ON DELETE CASCADE,
                    expires INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS passkey_session_expiry
                ON passkey_sessions(expires)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS passkey_session_credential
                ON passkey_sessions(credential_id)
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    passkey_account_session_revocation
                AFTER UPDATE OF blocked, role ON users
                WHEN NEW.blocked != 0
                    OR NEW.role != 'user'
                    OR OLD.blocked != NEW.blocked
                    OR OLD.role != NEW.role
                BEGIN
                    DELETE FROM passkey_sessions
                    WHERE credential_id IN (
                        SELECT k.credential_id
                        FROM account_passkeys k
                        JOIN passkey_identities p
                            ON p.user_handle = k.user_handle
                        WHERE p.user_id = NEW.id
                    );
                END
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    passkey_credential_session_revocation
                AFTER UPDATE OF revoked_at ON account_passkeys
                WHEN NEW.revoked_at IS NOT NULL
                BEGIN
                    DELETE FROM passkey_sessions
                    WHERE credential_id = NEW.credential_id;
                END
            """)

    def issue_verified(
        self,
        handle,
        credential_id,
        expected_counter,
        new_counter,
        backup_eligible,
        backed_up,
        *,
        expected_public_key=None,
        expected_epoch=None
    ):

        self._handle(handle)

        if expected_public_key is not None:
            if not isinstance(expected_public_key, bytes):
                raise ValueError("Invalid verified public key")
            if not 1 <= len(expected_public_key) <= 8192:
                raise ValueError("Invalid verified public key")

        CredentialStore._credential_id(credential_id)
        CredentialStore._counter(expected_counter)
        CredentialStore._counter(new_counter)

        if type(backup_eligible) is not bool:
            raise ValueError("Invalid backup eligibility")

        if type(backed_up) is not bool:
            raise ValueError("Invalid backup state")

        if backed_up and not backup_eligible:
            raise ValueError("Invalid backup state")

        if not (
            expected_counter == new_counter == 0
            or new_counter > expected_counter
        ):
            raise PermissionError("Invalid signature counter")

        token = secrets.token_urlsafe(32)

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            if self._active(conn, handle) is None:
                raise PermissionError("Account unavailable")

            if expected_epoch is not None:

                AccountSecurityEpoch(
                    self._connect
                ).require_current(
                    conn, handle, expected_epoch
                )

                if expected_public_key is None:
                    raise ValueError(
                        "Verified public key required"
                    )

            if expected_public_key is not None:

                key = conn.execute(
                    '''
                    SELECT public_key
                    FROM account_passkeys
                    WHERE credential_id = ?
                    AND user_handle = ?
                    AND revoked_at IS NULL
                    ''',
                    (credential_id, handle)
                ).fetchone()

                if key is None or key[0] != expected_public_key:

                    raise PermissionError(
                        "Verified credential changed"
                    )

            updated = conn.execute("""
                UPDATE account_passkeys
                SET sign_count = ?,
                    backed_up = ?
                WHERE credential_id = ?
                AND user_handle = ?
                AND sign_count = ?
                AND backup_eligible = ?
                AND revoked_at IS NULL
            """, (
                new_counter,
                int(backed_up),
                credential_id,
                handle,
                expected_counter,
                int(backup_eligible)
            ))

            if updated.rowcount != 1:
                raise PermissionError("Credential unavailable")

            now = int(time.time())

            conn.execute("""
                DELETE FROM passkey_sessions
                WHERE expires <= ?
            """, (now,))

            conn.execute("""
                DELETE FROM passkey_sessions
                WHERE credential_id = ?
            """, (credential_id,))

            conn.execute("""
                INSERT INTO passkey_sessions (
                    token_hash,
                    credential_id,
                    expires,
                    created_at
                ) VALUES (?, ?, ?, ?)
            """, (
                self._digest(token),
                credential_id,
                now + 3600,
                now
            ))

        return token

    def resolve_session(self, token):

        if not isinstance(token, str):
            return None

        if len(token) != 43 or not token.isascii():
            return None

        with closing(self._connect()) as conn:

            row = conn.execute("""
                SELECT u.id
                FROM passkey_sessions s
                JOIN account_passkeys k
                    ON k.credential_id = s.credential_id
                JOIN passkey_identities p
                    ON p.user_handle = k.user_handle
                JOIN users u
                    ON u.id = p.user_id
                WHERE s.token_hash = ?
                AND s.expires > ?
                AND k.revoked_at IS NULL
                AND u.role = 'user'
                AND u.blocked = 0
            """, (
                self._digest(token),
                int(time.time())
            )).fetchone()

            return row[0] if row else None

    def logout(self, token):

        if not isinstance(token, str):
            return False

        if len(token) != 43 or not token.isascii():
            return False

        with closing(self._connect()) as conn, conn:

            result = conn.execute("""
                DELETE FROM passkey_sessions
                WHERE token_hash = ?
            """, (self._digest(token),))

            return result.rowcount == 1
