#!/usr/bin/env python3
"""Consolidated release engineering package. Development preview, not production certification."""
from pathlib import Path
from datetime import datetime,timezone
import subprocess,sys,shutil
ROOT=Path(__file__).resolve().parent
OPS=r'''
"""Explicit local backup and release checks. No secrets are copied into Git."""
import argparse,json,os,sqlite3,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
from contextlib import closing
import database
ROOT=Path(__file__).resolve().parent
def backup():
    source=database.STORE/"development.sqlite3"
    if not source.is_file() or source.is_symlink() or database.STORE.is_symlink():
        raise RuntimeError("Missing or unsafe source database")
    directory=Path.home()/"kurdway-private-backups"
    directory.mkdir(mode=0o700,exist_ok=True)
    if directory.is_symlink():raise RuntimeError("Unsafe backup directory")
    os.chmod(directory,0o700)
    target=directory/("database-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
    try:
        with closing(database.connect()) as src,closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:raise RuntimeError("Backup integrity failed")
            if dst.execute("PRAGMA foreign_key_check").fetchone():raise RuntimeError("Foreign key integrity failed")
    except BaseException:
        target.unlink(missing_ok=True);raise
    return target
def checks():
    subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
    for name in ("maps.js","route-ui.js","community.js","media-studio.js","admin.js","account.js"):
        subprocess.run(["node","--check",name],cwd=ROOT,check=True)
    subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)
    subprocess.run(["git","diff","--cached","--check"],cwd=ROOT,check=True)
    return {"automated_checks":"passed","public_launch_approved":False,"billing":"not configured","offline_basemap":"not verified","routing_engine":"requires separate installation","browser_media":"requires device testing","moderation":"manual local review","accounts":"local test only"}
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["check","backup"]);a=p.parse_args()
    if a.action=="backup":print("PRIVATE BACKUP:",backup())
    else:print(json.dumps(checks(),indent=2))
if __name__=="__main__":main()
'''
TEST=r'''
import asyncio,sqlite3
from contextlib import closing
import database,release_ops
from platform_preview import ReadOnlyPreview
def test_backup_private(tmp_path,monkeypatch):
    monkeypatch.setattr(database,"STORE",tmp_path/".kurdway")
    monkeypatch.setattr(release_ops.Path,"home",classmethod(lambda cls:tmp_path))
    database.initialize()
    with closing(database.connect()) as db,db:
        db.execute("INSERT INTO users(email,email_verified_at) VALUES('test@example.com',CURRENT_TIMESTAMP)")
    target=release_ops.backup()
    assert target.stat().st_mode & 0o777==0o600
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT count(*) FROM users").fetchone()[0]==1
def test_preview_asgi_denies_private():
    async def exercise():
        async def downstream(scope,receive,send):raise AssertionError("Private request reached application")
        async def receive():return {"type":"http.request","body":b"","more_body":False}
        for path,method in [("/api/admin/overview","GET"),("/api/customer/export","GET"),("/api/community/posts","POST"),("/account","GET"),("/database.py","GET")]:
            messages=[]
            async def send(message):messages.append(message)
            await ReadOnlyPreview(downstream)({"type":"http","path":path,"method":method},receive,send)
            assert messages[0]["status"]==403
    asyncio.run(exercise())
'''
DOC="""# KURDWAY release gate

Development preview only. A successful automated build is not permission to launch publicly.

- Keep Codespaces port 8782 private. Run platform_preview.py, not the unrestricted server.
- Never commit SQLite databases, owner hashes, SMTP credentials, map API keys, OTP mail or personal tracks.
- Back up local SQLite using release_ops.py backup; keep the resulting private file outside the repository.
- Restore only to an isolated test directory after explicit review; no automatic overwrite.
- Use release_ops.py check before release.
- External membership requires production authentication, HTTPS, secure cookies, rate limits, privacy and abuse review.
- Complete browser tests, licensed asset review, verified geographic coverage, routing and offline tests before launch.
- No live billing, automatic moderation, rescue service or public media upload is enabled.
"""
def main():
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()
    if branch!="feature/v54-hiking-ui":raise SystemExit("Wrong development branch")
    for n in ("media-studio.js","community.py","geographic_search.py","platform_preview.py"):
        if not (ROOT/n).is_file():raise SystemExit("Missing prerequisite "+n)
    files={"release_ops.py":OPS,"test_release_ops.py":TEST,"RELEASE_GATE.md":DOC}
    for n in files:
        p=ROOT/n
        if p.is_symlink():raise SystemExit("Unsafe source")
        if p.exists() and p.read_text()!=files[n].rstrip()+"\n":raise SystemExit("Existing file requires review: "+n)
    created=[]
    try:
        for n,s in files.items():
            p=ROOT/n
            if not p.exists():
                p.write_text(s.rstrip()+"\n",encoding="utf-8");created.append(p)
        subprocess.run([sys.executable,"release_ops.py","check"],cwd=ROOT,check=True)
    except BaseException:
        for p in created:p.unlink(missing_ok=True)
        raise
    print("PRODUCTION BUILD PASS — development release checks only")
    print("Optional private database backup: python release_ops.py backup")
    print("Public launch is not approved.")
if __name__=="__main__":main()
