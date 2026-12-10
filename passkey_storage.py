"""Development-only WebAuthn credential storage.

Accepts credentials only after external WebAuthn verification.
Not connected to live accounts or production authentication.
"""

import sqlite3
import time

from contextlib import closing
from pathlib import Path


class CredentialStore:

    def __init__(self, path):

        self.path = Path(path)

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS passkey_credentials (
                    credential_id BLOB PRIMARY KEY NOT NULL,
                    user_id TEXT NOT NULL,
                    public_key BLOB NOT NULL,
                    sign_count INTEGER NOT NULL CHECK(sign_count >= 0),
                    created_at INTEGER NOT NULL,
                    revoked_at INTEGER
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS passkey_owner_index
                ON passkey_credentials(user_id)
            """)

    def _connect(self):

        conn = sqlite3.connect(self.path, timeout=10)

        conn.row_factory = sqlite3.Row

        return conn

    @staticmethod
    def _owner(user_id):

        if not isinstance(user_id, str):
            raise ValueError("Invalid owner")

        if not 1 <= len(user_id) <= 128:
            raise ValueError("Invalid owner")

    @staticmethod
    def _credential_id(credential_id):

        if not isinstance(credential_id, bytes):
            raise ValueError("Invalid credential ID")

        if not 1 <= len(credential_id) <= 1024:
            raise ValueError("Invalid credential ID")

    @staticmethod
    def _counter(value):

        if type(value) is not int:
            raise ValueError("Invalid signature counter")

        if not 0 <= value <= 4294967295:
            raise ValueError("Invalid signature counter")

    def register(
        self,
        user_id,
        credential_id,
        public_key,
        sign_count=0
    ):

        self._owner(user_id)
        self._credential_id(credential_id)
        self._counter(sign_count)

        if not isinstance(public_key, bytes):
            raise ValueError("Invalid public key")

        if not 1 <= len(public_key) <= 8192:
            raise ValueError("Invalid public key")

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                INSERT INTO passkey_credentials (
                    credential_id,
                    user_id,
                    public_key,
                    sign_count,
                    created_at
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                credential_id,
                user_id,
                public_key,
                sign_count,
                int(time.time())
            ))

    def get(self, user_id, credential_id):

        self._owner(user_id)
        self._credential_id(credential_id)

        with closing(self._connect()) as conn:

            row = conn.execute("""
                SELECT *
                FROM passkey_credentials
                WHERE user_id = ?
                AND credential_id = ?
                AND revoked_at IS NULL
            """, (user_id, credential_id)).fetchone()

            return dict(row) if row else None

    def list_active(self, user_id):

        self._owner(user_id)

        with closing(self._connect()) as conn:

            rows = conn.execute("""
                SELECT credential_id, created_at
                FROM passkey_credentials
                WHERE user_id = ?
                AND revoked_at IS NULL
                ORDER BY created_at
            """, (user_id,)).fetchall()

            return [dict(row) for row in rows]

    def revoke(self, user_id, credential_id):

        self._owner(user_id)
        self._credential_id(credential_id)

        with closing(self._connect()) as conn, conn:

            result = conn.execute("""
                UPDATE passkey_credentials
                SET revoked_at = ?
                WHERE user_id = ?
                AND credential_id = ?
                AND revoked_at IS NULL
            """, (
                int(time.time()),
                user_id,
                credential_id
            ))

            return result.rowcount == 1

    def update_counter(
        self,
        user_id,
        credential_id,
        expected,
        new
    ):

        self._owner(user_id)
        self._credential_id(credential_id)
        self._counter(expected)
        self._counter(new)

        if not (
            expected == new == 0
            or new > expected
        ):
            return False

        with closing(self._connect()) as conn, conn:

            result = conn.execute("""
                UPDATE passkey_credentials
                SET sign_count = ?
                WHERE user_id = ?
                AND credential_id = ?
                AND sign_count = ?
                AND revoked_at IS NULL
            """, (
                new,
                user_id,
                credential_id,
                expected
            ))

            return result.rowcount == 1
