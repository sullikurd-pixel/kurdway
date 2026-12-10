"""Development-only account-bound shared challenge store."""

import hashlib
import secrets
import time
from contextlib import closing
from account_security_epoch import AccountSecurityEpoch


class SharedChallengeStore:

    PURPOSES = {"registration", "authentication"}

    def __init__(self, connect, ttl=120, capacity=2048):

        if not callable(connect):
            raise ValueError("Invalid connector")

        if type(ttl) is not int or not 1 <= ttl <= 300:
            raise ValueError("Invalid lifetime")

        if type(capacity) is not int or not 1 <= capacity <= 10000:
            raise ValueError("Invalid capacity")

        self.connect = connect
        self.ttl = ttl
        self.capacity = capacity

    def _connect(self):

        conn = self.connect()

        try:
            conn.execute("PRAGMA foreign_keys=ON")

            if conn.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0] != 1:
                raise RuntimeError("Foreign keys unavailable")

            return conn

        except Exception:
            conn.close()
            raise

    @staticmethod
    def _hash(value):

        return hashlib.sha256(
            value.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _validate(handle, purpose, binding):

        if not isinstance(handle, bytes) or len(handle) != 32:
            raise ValueError("Invalid account handle")

        if not isinstance(purpose, str):
            raise ValueError("Invalid purpose")

        if purpose not in SharedChallengeStore.PURPOSES:
            raise ValueError("Invalid purpose")

        if not isinstance(binding, str):
            raise ValueError("Invalid binding")

        if not 1 <= len(binding) <= 256:
            raise ValueError("Invalid binding")

    @staticmethod
    def _active(conn, handle):

        return conn.execute("""
            SELECT 1
            FROM passkey_identities p
            JOIN users u ON u.id = p.user_id
            WHERE p.user_handle = ?
            AND u.blocked = 0
            AND u.role = 'user'
        """, (handle,)).fetchone() is not None

    def initialize(self):

        with closing(self._connect()) as conn, conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS shared_passkey_challenges (
                    identifier_hash TEXT PRIMARY KEY NOT NULL,
                    user_handle BLOB NOT NULL
                        REFERENCES passkey_identities(user_handle)
                        ON DELETE CASCADE,
                    purpose TEXT NOT NULL
                        CHECK(purpose IN (
                            'registration', 'authentication'
                        )),
                    binding_hash TEXT NOT NULL,
                    challenge BLOB NOT NULL
                        CHECK(length(challenge)=32),
                    expires INTEGER NOT NULL
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS shared_challenge_expiry
                ON shared_passkey_challenges(expires)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS shared_challenge_account
                ON shared_passkey_challenges(user_handle)
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    shared_challenge_account_revocation
                AFTER UPDATE OF blocked, role ON users
                WHEN OLD.blocked != NEW.blocked
                    OR OLD.role != NEW.role
                BEGIN
                    DELETE FROM shared_passkey_challenges
                    WHERE user_handle IN (
                        SELECT user_handle
                        FROM passkey_identities
                        WHERE user_id = NEW.id
                    );
                END
            """)

    def issue(self, handle, purpose, binding):

        self._validate(handle, purpose, binding)

        identifier = secrets.token_urlsafe(32)
        challenge = secrets.token_bytes(32)

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            if not self._active(conn, handle):
                raise PermissionError("Account unavailable")

            now = int(time.time())

            conn.execute("""
                DELETE FROM shared_passkey_challenges
                WHERE expires <= ?
            """, (now,))

            count = conn.execute("""
                SELECT COUNT(*)
                FROM shared_passkey_challenges
                WHERE user_handle = ?
            """, (handle,)).fetchone()[0]

            if count >= 10:
                raise PermissionError("Account capacity reached")

            total = conn.execute("""
                SELECT COUNT(*) FROM shared_passkey_challenges
            """).fetchone()[0]

            if total >= self.capacity:
                raise PermissionError("Store capacity reached")

            conn.execute("""
                INSERT INTO shared_passkey_challenges
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                self._hash(identifier),
                handle,
                purpose,
                self._hash(binding),
                challenge,
                now + self.ttl
            ))

        return identifier, challenge

    def consume(self, identifier, handle, purpose, binding):

        result = self._consume(
            identifier, handle, purpose, binding, False
        )

        return result

    def consume_with_epoch(
        self, identifier, handle, purpose, binding
    ):

        return self._consume(
            identifier, handle, purpose, binding, True
        )

    def _consume(
        self, identifier, handle, purpose, binding,
        include_epoch
    ):

        self._validate(handle, purpose, binding)

        if not isinstance(identifier, str):
            return None

        if len(identifier) != 43 or not identifier.isascii():
            return None

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            if not self._active(conn, handle):
                return None

            row = conn.execute("""
                DELETE FROM shared_passkey_challenges
                WHERE identifier_hash = ?
                AND user_handle = ?
                AND purpose = ?
                AND binding_hash = ?
                AND expires > ?
                RETURNING challenge
            """, (
                self._hash(identifier),
                handle,
                purpose,
                self._hash(binding),
                int(time.time())
            )).fetchone()

            if row is None:
                return None

            if include_epoch:

                epoch = AccountSecurityEpoch._current(
                    conn, handle
                )

                return row[0], epoch

            return row[0]
