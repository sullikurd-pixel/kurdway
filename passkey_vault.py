"""Development-only account-bound credential repository.

Only verified credentials may be supplied by the caller.
No live database migration or authentication endpoints.
"""

import sqlite3
import time

from contextlib import closing
from passkey_storage import CredentialStore
from member_registration_guard import MemberRegistrationGuard
from account_security_epoch import AccountSecurityEpoch


class AccountCredentialVault:

    def __init__(self, connector):

        if not callable(connector):
            raise ValueError("Invalid connector")

        self.connector = connector

    def _connect(self):

        conn = self.connector()

        try:
            conn.execute("PRAGMA foreign_keys=ON")

            if conn.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] != 1:
                raise RuntimeError("Foreign keys unavailable")

            conn.row_factory = sqlite3.Row

            return conn

        except Exception:
            conn.close()
            raise

    @staticmethod
    def _handle(handle):

        if not isinstance(handle, bytes):
            raise ValueError("Invalid identity")

        if len(handle) != 32:
            raise ValueError("Invalid identity")

    @staticmethod
    def _active(conn, handle):

        return conn.execute("""
            SELECT p.user_id
            FROM passkey_identities p
            JOIN users u ON u.id = p.user_id
            WHERE p.user_handle = ?
            AND u.blocked = 0
            AND u.role = 'user'
        """, (handle,)).fetchone()

    def initialize(self):

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS account_passkeys (
                    credential_id BLOB PRIMARY KEY NOT NULL,
                    user_handle BLOB NOT NULL
                        REFERENCES passkey_identities(user_handle)
                        ON DELETE CASCADE,
                    public_key BLOB NOT NULL,
                    sign_count INTEGER NOT NULL
                        CHECK(sign_count BETWEEN 0 AND 4294967295),
                    backup_eligible INTEGER NOT NULL
                        CHECK(backup_eligible IN (0,1)),
                    backed_up INTEGER NOT NULL
                        CHECK(backed_up IN (0,1)),
                    created_at INTEGER NOT NULL,
                    revoked_at INTEGER,
                    CHECK(backed_up <= backup_eligible)
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS account_passkey_owner
                ON account_passkeys(user_handle)
            """)

    def register_verified(
        self, handle, credential_id, public_key,
        sign_count=0, backup_eligible=False, backed_up=False,
        *,
        registration_session=None,
        expected_epoch=None
    ):

        self._handle(handle)
        CredentialStore._credential_id(credential_id)
        CredentialStore._counter(sign_count)

        if not isinstance(public_key, bytes):
            raise ValueError("Invalid public key")

        if not 1 <= len(public_key) <= 8192:
            raise ValueError("Invalid public key")

        if type(backup_eligible) is not bool:
            raise ValueError("Invalid backup eligibility")

        if type(backed_up) is not bool:
            raise ValueError("Invalid backup state")

        if backed_up and not backup_eligible:
            raise ValueError("Inconsistent backup state")

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            if self._active(conn, handle) is None:
                raise PermissionError("Account unavailable")

            if (
                registration_session is not None
                or expected_epoch is not None
            ):

                if registration_session is None:
                    raise PermissionError(
                        "Registration session required"
                    )

                if expected_epoch is None:
                    raise PermissionError(
                        "Security generation required"
                    )

                MemberRegistrationGuard.require_session(
                    conn, handle, registration_session
                )

                AccountSecurityEpoch(
                    self._connect
                ).require_current(
                    conn, handle, expected_epoch
                )

            count = conn.execute("""
                SELECT COUNT(*) FROM account_passkeys
                WHERE user_handle = ?
            """, (handle,)).fetchone()[0]

            if count >= 20:
                raise RuntimeError("Credential limit reached")

            conn.execute("""
                INSERT INTO account_passkeys (
                    credential_id, user_handle, public_key,
                    sign_count, backup_eligible, backed_up,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                credential_id, handle, public_key,
                sign_count, int(backup_eligible),
                int(backed_up), int(time.time())
            ))

    def get_active(self, handle, credential_id):

        self._handle(handle)
        CredentialStore._credential_id(credential_id)

        with closing(self._connect()) as conn:

            row = conn.execute("""
                SELECT k.*
                FROM account_passkeys k
                JOIN passkey_identities p
                    ON p.user_handle = k.user_handle
                JOIN users u ON u.id = p.user_id
                WHERE k.user_handle = ?
                AND k.credential_id = ?
                AND k.revoked_at IS NULL
                AND u.role = 'user'
                AND u.blocked = 0
            """, (handle, credential_id)).fetchone()

            return dict(row) if row else None

    def revoke(self, handle, credential_id):

        self._handle(handle)
        CredentialStore._credential_id(credential_id)

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            if self._active(conn, handle) is None:
                return False

            result = conn.execute("""
                UPDATE account_passkeys
                SET revoked_at = ?
                WHERE user_handle = ?
                AND credential_id = ?
                AND revoked_at IS NULL
            """, (
                int(time.time()), handle, credential_id
            ))

            return result.rowcount == 1
