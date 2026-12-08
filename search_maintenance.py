"""KurdWay automatic search index maintenance."""

import time
import logging
import fcntl
import argparse

from pathlib import Path
from contextlib import closing

from database import connect
from search_index import rebuild

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger("KurdWay.Search")

def maintain():

    with closing(connect()) as db:

        state = db.execute("""
            SELECT dirty FROM kw_search_state
            WHERE id=1
        """).fetchone()

        index_exists = db.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type='table'
            AND name='kw_search_v3'
        """).fetchone()

        triggers = db.execute("""
            SELECT COUNT(*) FROM sqlite_master
            WHERE type='trigger'
            AND name LIKE 'kw_dirty_%'
        """).fetchone()[0]

    if state != (0,) or not index_exists or triggers != 9:

        log.info("Search index requires maintenance")

        rebuild()

        log.info("Search index updated successfully")

    else:

        log.info("Search index is current")

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--watch",
        action="store_true"
    )

    args = parser.parse_args()

    lock_path = Path.home() / ".kurdway" / "search-maintenance.lock"

    with lock_path.open("a") as lock:

        try:
            fcntl.flock(
                lock.fileno(),
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:

            log.info("Maintenance robot already running")
            return

        log.info("KURDWAY SEARCH MAINTENANCE STARTED")

        while True:

            try:

                maintain()

            except Exception:

                log.exception(
                    "Maintenance failed; legacy search remains available"
                )

                if not args.watch:
                    raise

            if not args.watch:
                break

            time.sleep(60)

if __name__ == "__main__":
    main()
