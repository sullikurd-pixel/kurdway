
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
