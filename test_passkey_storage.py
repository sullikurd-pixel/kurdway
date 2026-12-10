import sqlite3

from concurrent.futures import ThreadPoolExecutor

import pytest

from passkey_storage import CredentialStore


@pytest.fixture
def store(tmp_path):
    return CredentialStore(tmp_path / "test-passkeys.sqlite3")


def register(store):
    store.register("user-a", b"credential-a", b"test-public-key")


def test_registration(store):
    register(store)
    assert store.get("user-a", b"credential-a") is not None


def test_public_key_preserved(store):
    register(store)
    assert store.get(
        "user-a", b"credential-a"
    )["public_key"] == b"test-public-key"


def test_wrong_owner(store):
    register(store)
    assert store.get("user-b", b"credential-a") is None


def test_duplicate_registration(store):
    register(store)

    with pytest.raises(sqlite3.IntegrityError):
        register(store)


def test_duplicate_cross_account(store):
    register(store)

    with pytest.raises(sqlite3.IntegrityError):
        store.register(
            "user-b",
            b"credential-a",
            b"other-key"
        )


def test_multiple_passkeys(store):
    register(store)

    store.register(
        "user-a", b"credential-b", b"test-public-key"
    )

    assert len(store.list_active("user-a")) == 2


def test_list_owner_isolation(store):
    register(store)
    assert store.list_active("user-b") == []


def test_public_key_not_in_list(store):
    register(store)
    assert "public_key" not in store.list_active("user-a")[0]


def test_revoke(store):
    register(store)

    assert store.revoke("user-a", b"credential-a")
    assert store.get("user-a", b"credential-a") is None
    assert store.list_active("user-a") == []


def test_wrong_owner_revoke(store):
    register(store)

    assert not store.revoke("user-b", b"credential-a")

    assert store.get("user-a", b"credential-a")


def test_double_revoke(store):
    register(store)

    assert store.revoke("user-a", b"credential-a")
    assert not store.revoke("user-a", b"credential-a")


def test_increase_counter(store):
    register(store)

    assert store.update_counter(
        "user-a", b"credential-a", 0, 1
    )


def test_stale_counter(store):
    register(store)

    assert store.update_counter(
        "user-a", b"credential-a", 0, 1
    )

    assert not store.update_counter(
        "user-a", b"credential-a", 0, 2
    )


def test_counter_rollback(store):
    register(store)

    assert store.update_counter(
        "user-a", b"credential-a", 0, 5
    )

    assert not store.update_counter(
        "user-a", b"credential-a", 5, 4
    )


def test_wrong_owner_counter(store):
    register(store)

    assert not store.update_counter(
        "user-b", b"credential-a", 0, 1
    )


def test_revoked_counter(store):
    register(store)

    store.revoke("user-a", b"credential-a")

    assert not store.update_counter(
        "user-a", b"credential-a", 0, 1
    )


def test_zero_counter_authenticator(store):
    register(store)

    assert store.update_counter(
        "user-a", b"credential-a", 0, 0
    )


def test_concurrent_counter_updates(store):
    register(store)

    def update(_):
        return store.update_counter(
            "user-a", b"credential-a", 0, 1
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(update, range(16)))

    assert results.count(True) == 1


def test_persistence(tmp_path):
    path = tmp_path / "persistence.sqlite3"

    register(CredentialStore(path))

    assert CredentialStore(path).get(
        "user-a", b"credential-a"
    )


@pytest.mark.parametrize("owner", ["", None, "x" * 129])
def test_invalid_owner(store, owner):

    with pytest.raises(ValueError):
        store.register(owner, b"id", b"key")


@pytest.mark.parametrize("identifier", [b"", None, b"x" * 1025])
def test_invalid_identifier(store, identifier):

    with pytest.raises(ValueError):
        store.register("user-a", identifier, b"key")


@pytest.mark.parametrize("key", [b"", None, b"x" * 8193])
def test_invalid_key(store, key):

    with pytest.raises(ValueError):
        store.register("user-a", b"id", key)


@pytest.mark.parametrize("counter", [-1, True, 4294967296])
def test_invalid_counter(store, counter):

    with pytest.raises(ValueError):
        store.register("user-a", b"id", b"key", counter)


def test_revoked_credential_cannot_be_reregistered(store):
    register(store)

    store.revoke("user-a", b"credential-a")

    with pytest.raises(sqlite3.IntegrityError):
        register(store)
