"""Development-only transactional member registration guard."""

import hashlib
import re
import time

from contextlib import closing


class MemberRegistrationGuard:

    def __init__(self, connect):

        if not callable(connect):
            raise ValueError("Invalid connector")

        self.connect = connect

    @staticmethod
    def digest(token):

        if not isinstance(token, str):
            raise ValueError("Invalid member session")

        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise ValueError("Invalid member session")

        return hashlib.sha256(
            token.encode("ascii")
        ).hexdigest()

    def initialize(self):

        with closing(self.connect()) as conn, conn:

            conn.execute("PRAGMA foreign_keys=ON")

            if conn.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] != 1:
                raise RuntimeError("Foreign keys unavailable")

            conn.execute("BEGIN IMMEDIATE")

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    customer_session_security_revocation
                AFTER UPDATE OF blocked, role ON users
                WHEN OLD.blocked != NEW.blocked
                    OR OLD.role != NEW.role
                BEGIN
                    DELETE FROM customer_sessions
                    WHERE user_id=NEW.id;
                END
            """)

    @classmethod
    def require_session(cls, conn, handle, token):

        if not conn.in_transaction:
            raise RuntimeError("Transaction required")

        if not isinstance(handle, bytes) or len(handle) != 32:
            raise ValueError("Invalid account handle")

        row = conn.execute("""
            SELECT u.id
            FROM customer_sessions s
            JOIN users u ON u.id=s.user_id
            JOIN passkey_identities p ON p.user_id=u.id
            WHERE s.token_hash=?
            AND p.user_handle=?
            AND s.expires>?
            AND u.blocked=0
            AND u.role='user'
        """, (
            cls.digest(token),
            handle,
            int(time.time())
        )).fetchone()

        if row is None:
            raise PermissionError("Registration not authorized")

        return row[0]

    def authorize(self, handle, token):

        with closing(self.connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            return self.require_session(
                conn, handle, token
            )
