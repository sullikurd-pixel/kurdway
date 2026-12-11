"""KurdWay automatic search index maintenance."""

import time
import logging
import fcntl
import argparse

from pathlib import Path
from contextlib import closing

from database import connect
from search_index import rebuild
from atlas_names import SEARCH_INDEX_VERSION

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger("KurdWay.Search")

def maintain():
    """Recover absent or outdated search infrastructure."""

    expected = {
        f"kw_dirty_{table}_{operation}"
        for table in (
            "geographic_peaks",
            "geographic_places",
            "public_geo_expansion"
        )
        for operation in ("insert", "update", "delete")
    }

    with closing(connect()) as db:
        tables = {
            row[0]
            for row in db.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table'
                AND name IN (
                    'kw_search_state',
                    'kw_search_v3',
                    'kw_search_version'
                )
            """)
        }

        triggers = {
            row[0]
            for row in db.execute("""
                SELECT name FROM sqlite_master
                WHERE type='trigger'
                AND name LIKE 'kw_dirty_%'
            """)
        }

        state = None

        if "kw_search_state" in tables:
            state = db.execute("""
                SELECT dirty FROM kw_search_state
                WHERE id=1
            """).fetchone()

        version = None

        if "kw_search_version" in tables:
            version = db.execute(
                "SELECT version FROM kw_search_version WHERE id=1"
            ).fetchone()

        candidate_tables = {
            row[0]
            for row in db.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table'
                AND name IN (
                    'kw_typo_terms',
                    'kw_typo_keys',
                    'kw_typo_objects'
                )
            """)
        }

    candidate_ready = candidate_tables == {
        "kw_typo_terms",
        "kw_typo_keys",
        "kw_typo_objects"
    }

    if (
        not candidate_ready
        or version != (SEARCH_INDEX_VERSION,)
        or state != (0,)
        or "kw_search_v3" not in tables
        or not expected.issubset(triggers)
    ):
        log.info("Search index requires recovery")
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

    lock_path.parent.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True
    )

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
