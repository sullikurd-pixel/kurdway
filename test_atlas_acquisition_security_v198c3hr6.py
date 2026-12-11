import hashlib
import json

from pathlib import Path

import pytest

import atlas_data_sources as engine


PAYLOAD = b"KURDWAY-GEOGRAPHIC-TEST-DATA" * 100

CHECKSUM = hashlib.md5(
    PAYLOAD,
    usedforsecurity=False
).hexdigest()


@pytest.fixture
def simulation(tmp_path, monkeypatch):

    root = tmp_path / "geodata"

    calls = []

    url = engine.source_url("ir")

    resolved_url = url.replace(
        "-latest.osm.pbf",
        "-261210.osm.pbf"
    )

    monkeypatch.setattr(
        engine,
        "provider_checksum",
        lambda region: CHECKSUM
    )

    monkeypatch.setattr(
        engine,
        "resolve_extract",
        lambda original: {
            "url": resolved_url,
            "bytes": len(PAYLOAD),
            "redirect_chain": [
                {"url": original, "status": 307},
                {"url": resolved_url, "status": 200}
            ]
        }
    )

    monkeypatch.setattr(
        engine,
        "storage_ready",
        lambda path, size: 10 * 1024**3
    )

    def fake_download(command, **kwargs):

        calls.append(command)

        assert command[0] == "/usr/bin/curl"
        assert command[1] == "--disable"
        assert "--location" not in command
        assert command[-2] == "--"
        assert command[-1] == resolved_url
        assert kwargs.get("shell", False) is False

        output = Path(
            command[
                command.index("--output") + 1
            ]
        )

        previous = (
            output.read_bytes()
            if output.exists()
            else b""
        )

        assert PAYLOAD.startswith(previous)

        output.write_bytes(PAYLOAD)

    monkeypatch.setattr(
        engine.subprocess,
        "run",
        fake_download
    )

    return root, calls


def test_complete_acquisition(simulation):

    root, calls = simulation

    record = engine.acquire("ir", root)

    final = root / "raw" / record["file"]

    assert final.read_bytes() == PAYLOAD
    assert record["provider_md5"] == CHECKSUM

    assert record["sha256"] == (
        hashlib.sha256(PAYLOAD).hexdigest()
    )

    assert len(calls) == 1

    assert record["navigation_verified"] is False
    assert record["public_release_approved"] is False

    manifest = (
        root / "manifests"
        / f"ir-{CHECKSUM}.json"
    )

    assert json.loads(
        manifest.read_text()
    ) == record


def test_resume_partial_acquisition(simulation):

    root, calls = simulation

    raw = root / "raw"
    raw.mkdir(mode=0o700, parents=True)
    root.chmod(0o700)

    partial = raw / f"ir-{CHECKSUM}.part"

    partial.touch(
        mode=0o600,
        exist_ok=False
    )

    partial.write_bytes(PAYLOAD[:100])

    partial.chmod(0o600)

    assert partial.stat().st_mode & 0o777 == 0o600

    engine.safe_file(partial)

    record = engine.acquire("ir", root)

    assert len(calls) == 1
    assert "--continue-at" in calls[0]

    assert (
        raw / record["file"]
    ).read_bytes() == PAYLOAD

    assert not partial.exists()


def test_existing_extract_reused(simulation):

    root, calls = simulation

    first = engine.acquire("ir", root)
    second = engine.acquire("ir", root)

    assert first["sha256"] == second["sha256"]

    assert len(calls) == 1


def test_bad_checksum_rejected(
    simulation, monkeypatch
):

    root, calls = simulation

    def corrupt_download(command, **kwargs):

        path = Path(
            command[
                command.index("--output") + 1
            ]
        )

        path.write_bytes(
            b"x" * len(PAYLOAD)
        )

    monkeypatch.setattr(
        engine.subprocess,
        "run",
        corrupt_download
    )

    with pytest.raises(
        RuntimeError,
        match="checksum"
    ):
        engine.acquire("ir", root)

    assert not (
        root / "raw"
        / f"ir-{CHECKSUM}.osm.pbf"
    ).exists()


def test_partial_symlink_rejected(
    simulation, tmp_path
):

    root, calls = simulation

    raw = root / "raw"
    raw.mkdir(mode=0o700, parents=True)
    root.chmod(0o700)

    target = tmp_path / "protected.txt"
    target.write_text("unchanged")

    partial = raw / f"ir-{CHECKSUM}.part"

    partial.symlink_to(target)

    with pytest.raises(RuntimeError):

        engine.acquire("ir", root)

    assert target.read_text() == "unchanged"
    assert calls == []


def test_corrupt_existing_file_rejected(
    simulation
):

    root, calls = simulation

    record = engine.acquire("ir", root)

    final = root / "raw" / record["file"]

    final.write_bytes(
        b"x" * len(PAYLOAD)
    )

    with pytest.raises(RuntimeError):

        engine.acquire("ir", root)

    assert len(calls) == 1


def test_invalid_region_rejected(simulation):

    root, calls = simulation

    with pytest.raises(ValueError):

        engine.acquire("../unknown", root)

    assert calls == []


def test_provider_version_change(
    simulation, monkeypatch
):

    root, calls = simulation

    versions = iter([
        CHECKSUM,
        "0" * 32
    ])

    monkeypatch.setattr(
        engine,
        "provider_checksum",
        lambda region: next(versions)
    )

    with pytest.raises(
        RuntimeError,
        match="version changed"
    ):

        engine.acquire("ir", root)

    assert calls == []


def test_insufficient_storage(
    simulation, monkeypatch
):

    root, calls = simulation

    def blocked(*args):

        raise RuntimeError(
            "Insufficient disk space"
        )

    monkeypatch.setattr(
        engine,
        "storage_ready",
        blocked
    )

    with pytest.raises(
        RuntimeError,
        match="disk space"
    ):

        engine.acquire("ir", root)

    assert calls == []
