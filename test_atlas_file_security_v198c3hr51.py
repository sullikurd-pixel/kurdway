import json

import pytest

from atlas_file_security import (
    trusted_curl,
    private_directory,
    safe_file,
    acquisition_lock,
    atomic_private_write
)

from atlas_data_sources import (
    atomic_json,
    curl_command
)


def test_trusted_executable():

    assert trusted_curl() == "/usr/bin/curl"

    assert curl_command()[0] == "/usr/bin/curl"


def test_private_directory(tmp_path):

    path = private_directory(
        tmp_path / "geodata"
    )

    assert path.stat().st_mode & 0o777 == 0o700


def test_insecure_directory(tmp_path):

    path = tmp_path / "insecure"
    path.mkdir()
    path.chmod(0o777)

    with pytest.raises(RuntimeError):
        private_directory(path)


def test_symbolic_directory(tmp_path):

    target = tmp_path / "target"
    target.mkdir(mode=0o700)

    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)

    with pytest.raises(RuntimeError):
        private_directory(link)


def test_symbolic_file(tmp_path):

    target = tmp_path / "target"
    target.write_text("original")

    link = tmp_path / "link"
    link.symlink_to(target)

    with pytest.raises(RuntimeError):
        safe_file(link)

    assert target.read_text() == "original"


def test_dangling_symbolic_file(tmp_path):

    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")

    with pytest.raises(RuntimeError):
        safe_file(link)


def test_hardlink_rejected(tmp_path):

    target = tmp_path / "target"
    target.write_text("original")

    link = tmp_path / "link"
    link.hardlink_to(target)

    with pytest.raises(RuntimeError):
        safe_file(link)


def test_world_writable_file(tmp_path):

    path = tmp_path / "unsafe"
    path.write_text("data")
    path.chmod(0o666)

    with pytest.raises(RuntimeError):
        safe_file(path)


def test_directory_as_file_rejected(tmp_path):

    with pytest.raises(RuntimeError):
        safe_file(tmp_path)


def test_atomic_private_write(tmp_path):

    target = tmp_path / "metadata.json"

    atomic_private_write(target, "KurdWay")

    assert target.read_text() == "KurdWay"
    assert target.stat().st_mode & 0o777 == 0o600

    assert list(tmp_path.iterdir()) == [target]


def test_atomic_json_update(tmp_path):

    target = tmp_path / "manifest.json"

    atomic_json(target, {"version": 1})
    atomic_json(target, {"version": 2})

    assert json.loads(
        target.read_text()
    ) == {"version": 2}


def test_atomic_write_rejects_symlink(tmp_path):

    target = tmp_path / "target"
    target.write_text("original")

    link = tmp_path / "manifest.json"
    link.symlink_to(target)

    with pytest.raises(RuntimeError):
        atomic_private_write(link, "replacement")

    assert target.read_text() == "original"


def test_concurrent_acquisition_blocked(tmp_path):

    root = tmp_path / "geodata"

    with acquisition_lock(root):

        with pytest.raises(
            RuntimeError,
            match="already running"
        ):

            with acquisition_lock(root):
                pytest.fail("Unexpected lock acquisition")


def test_lock_released_after_exception(tmp_path):

    root = tmp_path / "geodata"

    with pytest.raises(ValueError):

        with acquisition_lock(root):
            raise ValueError("Test failure")

    with acquisition_lock(root):
        pass


def test_lock_symlink_blocked(tmp_path):

    root = private_directory(
        tmp_path / "geodata"
    )

    target = tmp_path / "target"
    target.write_text("original")

    (root / ".acquisition.lock").symlink_to(target)

    with pytest.raises(RuntimeError):

        with acquisition_lock(root):
            pytest.fail("Unsafe lock accepted")

    assert target.read_text() == "original"
