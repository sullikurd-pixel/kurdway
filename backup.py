"""Create a consistent local SQLite backup; never modify the live database."""
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

def backup(source: Path, folder: Path) -> Path:
    if not source.is_file() or source.is_symlink():
        raise RuntimeError("Database missing or unsafe")
    folder.mkdir(mode=0o700, parents=False, exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise RuntimeError("Unsafe backup folder")
    os.chmod(folder, 0o700)
    fd, name = tempfile.mkstemp(prefix=".backup-", suffix=".sqlite3", dir=folder)
    os.close(fd)
    temp = Path(name)
    try:
        with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro", uri=True)) as src, closing(sqlite3.connect(temp)) as dest:
            src.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Backup integrity check failed")
        target = folder / ("kurdway-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".sqlite3")
        os.link(temp,target)
        return target
    finally:
        temp.unlink(missing_ok=True)

if __name__ == "__main__":
    root=Path.home()/".kurdway"
    if root.is_symlink():
        raise SystemExit("Unsafe data directory")
    print("Verified database backup:",backup(root/"development.sqlite3",root/"backups"))


def verify_member_restore(snapshot: Path):
    """Rehearse a trusted member backup in memory. Never publish or replace a DB."""
    import shutil
    if not snapshot.is_file() or snapshot.resolve() != snapshot.absolute():
        raise ValueError("Unsafe member backup")
    if snapshot.stat().st_mode & 0o077:
        raise ValueError("Expected a private backup")
    footprint = sum(f.stat().st_size for f in
                    (snapshot, Path(str(snapshot)+"-wal"), Path(str(snapshot)+"-journal"))
                    if f.exists())
    if footprint > 224*1024**2 or shutil.disk_usage(snapshot.parent).free < 2*1024**3 + footprint:
        raise RuntimeError("Restore budget exceeded")
    with closing(sqlite3.connect(snapshot.as_uri()+"?mode=ro", uri=True)) as src, \
            closing(sqlite3.connect(":memory:")) as isolated:
        if src.execute("PRAGMA page_size").fetchone()[0]*src.execute(
                "PRAGMA page_count").fetchone()[0] > 224*1024**2:
            raise RuntimeError("Database exceeds restore budget")
        src.backup(isolated)
        isolated.execute("PRAGMA trusted_schema=OFF")
        tables = {r[0] for r in isolated.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        if not {"users", "customer_sessions"} <= tables:
            raise ValueError("Incompatible member schema")
        with isolated:
            isolated.execute("DELETE FROM customer_sessions")
            if "passkey_sessions" in tables:
                isolated.execute("DELETE FROM passkey_sessions")
            if "passkey_registration_grants" in tables:
                isolated.execute("DELETE FROM passkey_registration_grants")
            if "shared_passkey_challenges" in tables:
                isolated.execute("DELETE FROM shared_passkey_challenges")
        if (isolated.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or isolated.execute("PRAGMA foreign_key_check").fetchone()
                or isolated.execute("SELECT 1 FROM customer_sessions").fetchone()):
            raise RuntimeError("Isolated restore failed")
        return {"integrity": "ok", "sessions": 0, "activation_allowed": False}
