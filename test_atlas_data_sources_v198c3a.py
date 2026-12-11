import hashlib

import pytest

from atlas_data_sources import (
    SOURCES,
    source_url,
    parse_checksum,
    digest,
    storage_ready,
    atomic_json,
    MIN_FREE_BYTES,
    MAX_FILE_BYTES
)


@pytest.mark.parametrize(
    "region", sorted(SOURCES)
)
def test_approved_sources(region):

    url = source_url(region)

    assert url.startswith(
        "https://download.geofabrik.de/"
    )

    assert url.endswith(
        "-latest.osm.pbf"
    )


@pytest.mark.parametrize("region", [
    "unknown",
    "../",
    "https://example.com",
    ""
])
def test_unknown_sources(region):

    with pytest.raises(ValueError):

        source_url(region)


def test_checksum_parser():

    value = "a" * 32

    assert parse_checksum(
        value + "  extract.osm.pbf"
    ) == value


@pytest.mark.parametrize("value", [
    "", "bad", "z" * 32,
    None, 123, "a" * 31
])
def test_invalid_checksum(value):

    with pytest.raises(ValueError):

        parse_checksum(value)


def test_sha256(tmp_path):

    path = tmp_path / "sample"

    path.write_bytes(b"KurdWay")

    assert digest(path) == (
        hashlib.sha256(
            b"KurdWay"
        ).hexdigest()
    )


def test_md5_provider_checksum(tmp_path):

    path = tmp_path / "sample"

    path.write_bytes(b"KurdWay")

    assert digest(path, "md5") == (
        hashlib.md5(
            b"KurdWay",
            usedforsecurity=False
        ).hexdigest()
    )


@pytest.mark.parametrize("size", [
    0, -1, True,
    MAX_FILE_BYTES + 1
])
def test_invalid_download_size(
    tmp_path, size
):

    with pytest.raises(ValueError):

        storage_ready(
            tmp_path, size
        )


def test_disk_protection(
    tmp_path, monkeypatch
):

    from types import SimpleNamespace

    monkeypatch.setattr(
        "atlas_data_sources.shutil.disk_usage",
        lambda path: SimpleNamespace(
            free=MIN_FREE_BYTES
        )
    )

    with pytest.raises(RuntimeError):

        storage_ready(
            tmp_path, 1024
        )


def test_disk_ready(
    tmp_path, monkeypatch
):

    from types import SimpleNamespace

    monkeypatch.setattr(
        "atlas_data_sources.shutil.disk_usage",
        lambda path: SimpleNamespace(
            free=MIN_FREE_BYTES + 4096
        )
    )

    assert storage_ready(
        tmp_path, 1024
    ) > MIN_FREE_BYTES


def test_atomic_manifest(tmp_path):

    path = tmp_path / "manifest.json"

    atomic_json(path, {
        "source": "OpenStreetMap"
    })

    assert path.is_file()

    assert not path.with_suffix(
        ".tmp"
    ).exists()


def test_no_unsupported_digest(tmp_path):

    with pytest.raises(ValueError):

        digest(
            tmp_path / "sample",
            "unknown"
        )
