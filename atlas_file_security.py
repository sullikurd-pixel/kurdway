"""Private geographic storage and process controls."""

import fcntl
import os
import stat
import tempfile

from pathlib import Path
from contextlib import contextmanager

CURL_BINARY = Path("/usr/bin/curl")


def trusted_curl():

    info = CURL_BINARY.lstat()

    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or not os.access(CURL_BINARY, os.X_OK)
    ):
        raise RuntimeError(
            "Untrusted curl executable"
        )

    return str(CURL_BINARY)


def private_directory(path):

    path = Path(path)

    path.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True
    )

    if path.resolve() != path.absolute():
        raise RuntimeError(
            "Symbolic directory path prohibited"
        )

    info = path.lstat()

    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise RuntimeError(
            "Unsafe private directory"
        )

    return path


def safe_file(path):

    path = Path(path)

    try:
        info = path.lstat()

    except FileNotFoundError:
        return path

    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or info.st_mode & 0o022
    ):
        raise RuntimeError(
            "Unsafe geographic file"
        )

    return path


@contextmanager
def acquisition_lock(root):

    root = private_directory(root)

    path = safe_file(
        root / ".acquisition.lock"
    )

    descriptor = os.open(
        path,
        os.O_CREAT
        | os.O_RDWR
        | os.O_NOFOLLOW,
        0o600
    )

    try:

        info = os.fstat(descriptor)

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_mode & 0o077
        ):
            raise RuntimeError("Unsafe lock file")

        try:

            fcntl.flock(
                descriptor,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError as exc:

            raise RuntimeError(
                "Geographic acquisition already running"
            ) from exc

        yield

    finally:

        os.close(descriptor)


def atomic_private_write(path, content):

    path = Path(path)

    safe_file(path)

    temporary = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".kurdway-",
            suffix=".tmp",
            delete=False
        ) as stream:

            temporary = Path(stream.name)

            stream.write(content)
            stream.flush()

            os.fsync(stream.fileno())

        temporary.replace(path)

    finally:

        if temporary is not None:
            temporary.unlink(missing_ok=True)
