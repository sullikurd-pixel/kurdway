"""Isolated development account security generation.

The final authorization check must execute inside the
same database transaction as the protected operation.
"""

from contextlib import closing


class AccountSecurityEpoch:

    def __init__(self, connect):

        if not callable(connect):
            raise ValueError("Invalid database connector")

        self.connect = connect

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
    def _validate_handle(handle):

        if not isinstance(handle, bytes) or len(handle) != 32:
            raise ValueError("Invalid account handle")

    def initialize(self):

        with closing(self._connect()) as conn, conn:

            conn.execute("BEGIN IMMEDIATE")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS account_security_epochs (
                    user_handle BLOB PRIMARY KEY NOT NULL
                        REFERENCES passkey_identities(user_handle)
                        ON DELETE CASCADE,
                    epoch INTEGER NOT NULL DEFAULT 1
                        CHECK(typeof(epoch)='integer' AND epoch >= 1)
                )
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    account_security_epoch_identity_insert
                AFTER INSERT ON passkey_identities
                BEGIN
                    INSERT INTO account_security_epochs(
                        user_handle, epoch
                    ) VALUES(NEW.user_handle, 1);
                END
            """)

            conn.execute("""
                INSERT OR IGNORE INTO account_security_epochs(
                    user_handle, epoch
                )
                SELECT user_handle, 1
                FROM passkey_identities
            """)

            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS
                    account_security_epoch_status_change
                AFTER UPDATE OF blocked, role ON users
                WHEN OLD.blocked != NEW.blocked
                    OR OLD.role != NEW.role
                BEGIN
                    UPDATE account_security_epochs
                    SET epoch = epoch + 1
                    WHERE user_handle IN (
                        SELECT user_handle
                        FROM passkey_identities
                        WHERE user_id = NEW.id
                    );
                END
            """)

    @staticmethod
    def _current(conn, handle):

        row = conn.execute("""
            SELECT e.epoch
            FROM account_security_epochs e
            JOIN passkey_identities p
                ON p.user_handle=e.user_handle
            JOIN users u ON u.id=p.user_id
            WHERE e.user_handle=?
            AND u.blocked=0
            AND u.role='user'
        """, (handle,)).fetchone()

        if row is None:
            raise PermissionError("Account unavailable")

        return row[0]

    def snapshot(self, handle):

        self._validate_handle(handle)

        with closing(self._connect()) as conn:

            return self._current(conn, handle)

    def require_current(self, conn, handle, expected_epoch):

        self._validate_handle(handle)

        if type(expected_epoch) is not int or expected_epoch < 1:
            raise ValueError("Invalid security generation")

        if not conn.in_transaction:
            raise RuntimeError("Transaction required")

        if self._current(conn, handle) != expected_epoch:
            raise PermissionError("Account security state changed")

        return True
