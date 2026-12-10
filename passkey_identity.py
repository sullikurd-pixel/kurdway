"""Development-only passkey identity mapping.

The caller must supply an authorized database connection.
No live endpoint or authentication session is created.
"""

import secrets
import sqlite3

from contextlib import closing


class IdentityBridge:

    def __init__(self, connector):

        if not callable(connector):
            raise ValueError("Invalid database connector")

        self._connector = connector

    def _connect(self):

        conn = self._connector()

        try:

            conn.execute("PRAGMA foreign_keys=ON")

            if conn.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] != 1:

                raise RuntimeError(
                    "Foreign key protection unavailable"
                )

            return conn

        except Exception:

            conn.close()
            raise

    @staticmethod
    def _validate_user_id(user_id):

        if type(user_id) is not int:
            raise ValueError("Invalid account identity")

        if not 1 <= user_id <= 9223372036854775807:
            raise ValueError("Invalid account identity")

    def initialize(self):

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS passkey_identities (
                    user_id INTEGER PRIMARY KEY
                        REFERENCES users(id) ON DELETE CASCADE,
                    user_handle BLOB NOT NULL UNIQUE
                        CHECK(
                            typeof(user_handle) = 'blob'
                            AND length(user_handle) = 32
                        ),
                    created_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def ensure_identity(self, user_id):

        self._validate_user_id(user_id)

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            account = conn.execute("""
                SELECT id
                FROM users
                WHERE id = ?
                AND role = 'user'
                AND blocked = 0
            """, (user_id,)).fetchone()

            if account is None:

                raise PermissionError(
                    "Account unavailable"
                )

            existing = conn.execute("""
                SELECT user_handle
                FROM passkey_identities
                WHERE user_id = ?
            """, (user_id,)).fetchone()

            if existing:

                return existing[0]

            handle = secrets.token_bytes(32)

            conn.execute("""
                INSERT INTO passkey_identities (
                    user_id,
                    user_handle
                ) VALUES (?, ?)
            """, (user_id, handle))

            return handle

    def resolve_identity(self, handle):

        if not isinstance(handle, bytes):
            return None

        if len(handle) != 32:
            return None

        with closing(self._connect()) as conn:

            row = conn.execute("""
                SELECT u.id
                FROM passkey_identities p
                JOIN users u ON u.id = p.user_id
                WHERE p.user_handle = ?
                AND u.role = 'user'
                AND u.blocked = 0
            """, (handle,)).fetchone()

            return row[0] if row else None
