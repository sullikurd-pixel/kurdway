"""Development-only registration authorization.

The session resolver must be a trusted server-side
function that resolves an authenticated member session.

This module must not be exposed directly as an HTTP API.
"""

import hashlib
import secrets
import sqlite3
import time

from contextlib import closing


class RegistrationAuthorization:

    def __init__(self, connect, resolve_session):

        if not callable(connect):
            raise ValueError("Invalid connector")

        if not callable(resolve_session):
            raise ValueError("Invalid session resolver")

        self.connect = connect
        self.resolve_session = resolve_session

    @staticmethod
    def _hash(value):

        if not isinstance(value, str):
            raise ValueError("Invalid token")

        if not 32 <= len(value) <= 256:
            raise ValueError("Invalid token length")

        if not value.isascii():
            raise ValueError("Invalid token encoding")

        return hashlib.sha256(
            value.encode("ascii")
        ).hexdigest()

    def _connect(self):

        conn = self.connect()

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

    def initialize(self):

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS
                    passkey_registration_grants (
                        grant_hash TEXT PRIMARY KEY NOT NULL,
                        user_handle BLOB NOT NULL
                            REFERENCES passkey_identities(user_handle)
                            ON DELETE CASCADE,
                        session_hash TEXT NOT NULL,
                        expires INTEGER NOT NULL
                    )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                    registration_grant_expiry
                ON passkey_registration_grants(expires)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                    registration_grant_account
                ON passkey_registration_grants(user_handle)
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    registration_grant_account_revocation
                AFTER UPDATE OF blocked, role ON users
                WHEN OLD.blocked != NEW.blocked
                    OR OLD.role != NEW.role
                    OR NEW.blocked != 0
                    OR NEW.role != 'user'
                BEGIN
                    DELETE FROM passkey_registration_grants
                    WHERE user_handle IN (
                        SELECT user_handle
                        FROM passkey_identities
                        WHERE user_id = NEW.id
                    );
                END
            """)

    @staticmethod
    def _account(conn, user_id):

        row = conn.execute("""
            SELECT p.user_handle
            FROM passkey_identities p
            JOIN users u ON u.id = p.user_id
            WHERE u.id = ?
            AND u.role = 'user'
            AND u.blocked = 0
        """, (user_id,)).fetchone()

        return row[0] if row else None

    def issue(self, session_token):

        session_hash = self._hash(session_token)

        user_id = self.resolve_session(session_token)

        if type(user_id) is not int or user_id <= 0:

            raise PermissionError("Session unavailable")

        token = secrets.token_urlsafe(32)

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            handle = self._account(conn, user_id)

            if handle is None:

                raise PermissionError("Account unavailable")

            now = int(time.time())

            conn.execute("""
                DELETE FROM passkey_registration_grants
                WHERE expires <= ?
            """, (now,))

            conn.execute("""
                DELETE FROM passkey_registration_grants
                WHERE user_handle = ?
                AND session_hash = ?
            """, (handle, session_hash))

            count = conn.execute("""
                SELECT COUNT(*)
                FROM passkey_registration_grants
                WHERE user_handle = ?
            """, (handle,)).fetchone()[0]

            if count >= 5:

                raise PermissionError(
                    "Registration limit reached"
                )

            total = conn.execute("""
                SELECT COUNT(*)
                FROM passkey_registration_grants
            """).fetchone()[0]

            if total >= 10000:

                raise PermissionError(
                    "Registration temporarily unavailable"
                )

            conn.execute("""
                INSERT INTO passkey_registration_grants
                VALUES (?, ?, ?, ?)
            """, (
                self._hash(token),
                handle,
                session_hash,
                now + 120
            ))

        return token

    def consume(self, grant_token, session_token):

        grant_hash = self._hash(grant_token)

        session_hash = self._hash(session_token)

        user_id = self.resolve_session(session_token)

        if type(user_id) is not int or user_id <= 0:

            return None

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            handle = self._account(conn, user_id)

            if handle is None:

                return None

            deleted = conn.execute("""
                DELETE FROM passkey_registration_grants
                WHERE grant_hash = ?
                AND user_handle = ?
                AND session_hash = ?
                AND expires > ?
            """, (
                grant_hash,
                handle,
                session_hash,
                int(time.time())
            ))

            if deleted.rowcount != 1:

                return None

        return user_id
