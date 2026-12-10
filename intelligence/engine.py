"""KurdWay Live Intelligence Foundation."""

import hashlib
import json
import sqlite3
import time
import re
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from defusedxml import ElementTree

ROOT = Path(__file__).resolve().parent
DATA = Path.home() / "KURDWAY" / "intelligence"
MAX_BYTES = 2 * 1024 * 1024

REGIONS = (
    "kurdistan", "zagros", "halgurd",
    "qandil", "qendil", "hawraman",
    "hewraman", "kurdish",
    "کوردستان", "هەورامان", "هەڵگورد",
    "قەندیل", "كردستان", "کردستان"
)

NATURE = (
    "mountain", "hiking", "trail",
    "nature", "wildlife", "waterfall",
    "forest", "tourism", "landscape",
    "چیا", "سروشت", "گەشت",
    "çiya", "xweza", "rewand",
    "کوه", "طبیعت", "dağ"
)

TECH = (
    "mapping", "geospatial", "maplibre",
    "openstreetmap", "brouter",
    "satellite", "gnss", "gps",
    "cybersecurity", "routing",
    "artificial intelligence",
    "vulnerability", "security update"
)

SAFETY = (
    "landmine", "minefield", "avalanche",
    "wildfire", "flood", "earthquake",
    "missing person", "closed trail",
    "military", "explosion", "warning"
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def classify(text):
    text = text.casefold()
    regional = any(w in text for w in REGIONS)
    natural = any(w in text for w in NATURE)
    safety = any(w in text for w in SAFETY)

    if regional and safety:
        return "safety_review"

    if regional and natural:
        return "nature"

    if regional:
        return "regional_review"

    if any(w in text for w in TECH):
        return "technology"

    return None


def valid_url(url):
    if not isinstance(url, str) or len(url) > 3000:
        return False

    try:
        p = urlsplit(url)
        return (
            p.scheme == "https"
            and bool(p.hostname)
            and not p.username
            and not p.password
        )
    except ValueError:
        return False


def init_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)

    db.execute("""
        CREATE TABLE IF NOT EXISTS discoveries (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            category TEXT NOT NULL,
            discovered_at TEXT NOT NULL,
            publication_status TEXT NOT NULL
        )
    """)

    db.commit()
    return db


def save_item(db, source, title, url):

    if not valid_url(url):
        return False

    title = " ".join(str(title).split())[:500]

    if not title:
        return False

    category = classify(source + ' ' + title)

    if not category:
        return False

    key = hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()

    row = db.execute("""
        INSERT OR IGNORE INTO discoveries
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        key,
        source[:200],
        title,
        url,
        category,
        utc_now(),
        "pending_review"
    ))

    db.commit()
    return row.rowcount == 1


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_feed(source):

    if source.get("approved") is not True:
        return []

    url = source["url"]

    allowed_feeds = {
        "https://blog.openstreetmap.org/feed/",
        "https://github.com/maplibre/maplibre-gl-js/releases.atom",
        "https://github.com/abrensch/brouter/releases.atom"
    }

    if url not in allowed_feeds:
        raise ValueError("Feed endpoint not allowlisted")

    if not valid_url(url):
        raise ValueError("Invalid feed URL")

    request = Request(url, headers={
        "User-Agent": "KurdWay-Intelligence/0.1"
    })

    opener = build_opener(NoRedirect())

    with opener.open(request, timeout=20) as response:
        raw = response.read(MAX_BYTES + 1)

    if len(raw) > MAX_BYTES:
        raise ValueError("Feed too large")

    if re.search(br'<!\s*(DOCTYPE|ENTITY)', raw, re.I):
        raise ValueError("Unsafe XML")

    root = ElementTree.fromstring(
        raw,
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True
    )
    items = []

    for node in root.iter():
        tag = node.tag.split("}")[-1]

        if tag not in ("item", "entry"):
            continue

        title = ""
        link = ""

        for child in node:
            kind = child.tag.split("}")[-1]

            if kind == "title":
                title = "".join(child.itertext())

            elif kind == "link":
                if child.attrib.get("rel", "alternate") == "alternate":
                    link = child.attrib.get("href") or child.text or ""

        if title and link:
            items.append((title, link))

        if len(items) >= 500:
            break

    return items


def scan():

    config = json.loads(
        (ROOT / "sources.json").read_text()
    )

    DATA.mkdir(parents=True, exist_ok=True)

    db = init_db(DATA / "discoveries.sqlite3")

    added = 0
    errors = 0

    try:
        for source in config["sources"]:
            if source.get("approved") is not True:
                continue

            try:
                for title, url in read_feed(source):
                    added += save_item(
                        db, source["name"], title, url
                    )

            except Exception as exc:
                errors += 1
                print("SOURCE ERROR:", type(exc).__name__)

        total = db.execute(
            "SELECT COUNT(*) FROM discoveries"
        ).fetchone()[0]

        print(json.dumps({
            "checked_at": utc_now(),
            "new_discoveries": added,
            "stored_discoveries": total,
            "source_errors": errors,
            "approved_sources": sum(
                s.get("approved") is True
                for s in config["sources"]
            ),
            "automatic_publication": False
        }, ensure_ascii=False))

    finally:
        db.close()


if __name__ == "__main__":
    scan()
