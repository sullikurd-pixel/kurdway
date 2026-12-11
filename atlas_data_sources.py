"""Controlled OSM extract acquisition.

Raw extracts remain outside the Git repository.
No production database modification.
"""

import hashlib
from atlas_secure_redirect import resolve_extract
import json
import re
import shutil
import subprocess

from atlas_file_security import (
    trusted_curl,
    private_directory,
    safe_file,
    acquisition_lock,
    atomic_private_write
)
from atlas_network_security import validate_source_url

from pathlib import Path
from datetime import datetime, timezone

BASE = "https://download.geofabrik.de"

SOURCES = {
    "ir": {
        "region": "Rojhilat",
        "country": "Iran",
        "path": "asia/iran/iran"
    },
    "iq": {
        "region": "Basur",
        "country": "Iraq",
        "path": "asia/iraq/iraq"
    },
    "tr": {
        "region": "Bakur",
        "country": "Turkey",
        "path": "europe/turkey/turkey"
    },
    "sy": {
        "region": "Rojava",
        "country": "Syria",
        "path": "asia/syria/syria"
    }
}

MIN_FREE_BYTES = 4 * 1024**3
MAX_FILE_BYTES = 2 * 1024**3

MD5_PATTERN = re.compile(
    r"^[a-fA-F0-9]{32}$"
)


def source_url(region):

    if region not in SOURCES:
        raise ValueError("Unsupported region")

    return validate_source_url(
        BASE + "/"
        + SOURCES[region]["path"]
        + "-latest.osm.pbf",
        "download.geofabrik.de"
    )


def digest(path, algorithm="sha256"):

    if algorithm not in {
        "sha256", "md5"
    }:
        raise ValueError("Unsupported digest")

    if algorithm == "md5":

        # Provider checksum compatibility only.
        h = hashlib.md5(
            usedforsecurity=False
        )

    else:

        h = hashlib.sha256()

    with Path(path).open("rb") as stream:

        for block in iter(
            lambda: stream.read(1024 * 1024),
            b""
        ):
            h.update(block)

    return h.hexdigest()


def parse_checksum(value):

    if not isinstance(value, str):
        raise ValueError("Invalid checksum")

    parts = value.strip().split()

    if not parts:
        raise ValueError("Empty checksum")

    checksum = parts[0]

    if not MD5_PATTERN.fullmatch(checksum):
        raise ValueError("Invalid checksum")

    return checksum.lower()


def storage_ready(directory, expected_bytes):

    if (
        type(expected_bytes) is not int
        or not 0 < expected_bytes <= MAX_FILE_BYTES
    ):
        raise ValueError("Invalid download size")

    free = shutil.disk_usage(directory).free

    if free - expected_bytes < MIN_FREE_BYTES:
        raise RuntimeError(
            "Insufficient disk space"
        )

    return free


def curl_command():

    return [
        trusted_curl(),
        "--disable",
        "--fail",
        "--silent",
        "--show-error",
        "--max-redirs", "0",
        "--proto", "=https",
        "--proto-redir", "=https",
        "--connect-timeout", "20",
        "--retry", "2",
        "--retry-delay", "10"
    ]


def provider_checksum(region):

    result = subprocess.run(
        curl_command() + [
            "--max-time", "90",
            "--max-filesize", "4096",
            "--",
            source_url(region) + ".md5"
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=120
    )

    return parse_checksum(result.stdout)


def download_size(region):

    result = resolve_extract(
        source_url(region)
    )

    size = result["bytes"]

    if not 0 < size <= MAX_FILE_BYTES:

        raise RuntimeError(
            "Source exceeds configured size limit"
        )

    return size



def atomic_json(path, data):

    atomic_private_write(
        path,
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
        )
    )


def acquire(region, root):

    source_url(region)

    with acquisition_lock(root):
        return _acquire_locked(region, root)


def _acquire_locked(region, root):

    url = source_url(region)
    root = Path(root)

    raw = root / "raw"
    manifests = root / "manifests"

    private_directory(raw)
    private_directory(manifests)

    expected = provider_checksum(region)

    resolved = resolve_extract(url)

    size = resolved["bytes"]

    if not 0 < size <= MAX_FILE_BYTES:
        raise RuntimeError("Invalid extract size")

    resolved_url = resolved["url"]

    if provider_checksum(region) != expected:
        raise RuntimeError("Provider version changed")

    final = raw / f"{region}-{expected}.osm.pbf"

    partial = raw / f"{region}-{expected}.part"

    manifest = manifests / f"{region}-{expected}.json"

    safe_file(final)
    safe_file(partial)
    safe_file(manifest)

    if final.exists():

        if (
            final.stat().st_size != size
            or digest(final, "md5") != expected
        ):
            raise RuntimeError(
                "Existing extract checksum mismatch"
            )

    else:

        partial_size = (
            partial.stat().st_size
            if partial.exists()
            else 0
        )

        if partial_size > size:
            raise RuntimeError(
                "Invalid partial download"
            )

        storage_ready(
            raw,
            max(1, size - partial_size)
        )

        if partial_size < size:

            # Create new partial files with private permissions.
            # Existing partial files have already been validated.

            if not partial.exists():
                partial.touch(
                    mode=0o600,
                    exist_ok=False
                )

            safe_file(partial)

            subprocess.run(
                curl_command() + [
                    "--max-time", "1800",
                    "--max-filesize", str(size),
                    "--continue-at", "-",
                    "--output", str(partial),
                    "--",
                    resolved_url
                ],
                check=True,
                timeout=1900
            )

        safe_file(partial)

        if partial.stat().st_size != size:

            raise RuntimeError(
                "Incomplete download"
            )

        if digest(partial, "md5") != expected:

            raise RuntimeError(
                "Provider checksum mismatch"
            )

        if provider_checksum(region) != expected:

            raise RuntimeError(
                "Provider extract changed during download"
            )

        partial.replace(final)

    record = {
        "region": region,
        "country": SOURCES[region]["country"],
        "source": "OpenStreetMap",
        "provider": "Geofabrik",
        "source_url": url,
        "resolved_source_url": resolved_url,
        "redirect_chain": resolved["redirect_chain"],
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "file": final.name,
        "bytes": final.stat().st_size,
        "provider_md5": expected,
        "sha256": digest(final),
        "verified_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "provider_checksum_matched": True,
        "geographic_content_verified": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False,
        "production_database_modified": False
    }

    atomic_json(manifest, record)

    return record
