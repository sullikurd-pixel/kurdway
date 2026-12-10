from concurrent.futures import ThreadPoolExecutor

import pytest

from passkey_challenge import ChallengeStore


def test_challenge_length():
    store = ChallengeStore()
    identifier, challenge = store.issue("registration", "session-a")

    assert len(identifier) == 43
    assert len(challenge) == 32


def test_unique_challenges():
    store = ChallengeStore()

    results = [
        store.issue("authentication", "session-a")
        for _ in range(100)
    ]

    assert len({i for i, _ in results}) == 100
    assert len({c for _, c in results}) == 100


def test_valid_challenge():
    store = ChallengeStore()

    i, value = store.issue("registration", "session-a")

    assert store.consume(
        i, "registration", "session-a"
    ) == value


def test_replay_rejected():
    store = ChallengeStore()

    i, value = store.issue("authentication", "session-a")

    assert store.consume(
        i, "authentication", "session-a"
    ) == value

    assert store.consume(
        i, "authentication", "session-a"
    ) is None


def test_expired_challenge():
    now = [100.0]

    store = ChallengeStore(
        ttl=120, clock=lambda: now[0]
    )

    i, _ = store.issue("authentication", "session-a")

    now[0] += 120

    assert store.consume(
        i, "authentication", "session-a"
    ) is None


def test_wrong_session_rejected():
    store = ChallengeStore()

    i, value = store.issue("registration", "session-a")

    assert store.consume(
        i, "registration", "session-b"
    ) is None

    assert store.consume(
        i, "registration", "session-a"
    ) == value


def test_wrong_purpose_rejected():
    store = ChallengeStore()

    i, value = store.issue("registration", "session-a")

    assert store.consume(
        i, "authentication", "session-a"
    ) is None

    assert store.consume(
        i, "registration", "session-a"
    ) == value


def test_unknown_challenge():
    store = ChallengeStore()

    assert store.consume(
        "x" * 43, "registration", "session-a"
    ) is None


def test_capacity_protection():
    store = ChallengeStore(capacity=1)

    store.issue("registration", "session-a")

    with pytest.raises(RuntimeError):
        store.issue("registration", "session-b")


def test_expired_entries_removed():
    now = [100.0]

    store = ChallengeStore(
        ttl=10, capacity=1, clock=lambda: now[0]
    )

    store.issue("registration", "session-a")

    now[0] += 11

    i, value = store.issue("registration", "session-b")

    assert store.consume(
        i, "registration", "session-b"
    ) == value


def test_concurrent_replay():
    store = ChallengeStore()

    i, value = store.issue("authentication", "session-a")

    def consume(_):
        return store.consume(
            i, "authentication", "session-a"
        )

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(consume, range(64)))

    assert results.count(value) == 1
    assert results.count(None) == 63


@pytest.mark.parametrize("binding", ["", None, "x" * 257])
def test_invalid_binding(binding):
    store = ChallengeStore()

    with pytest.raises(ValueError):
        store.issue("registration", binding)


def test_invalid_purpose():
    store = ChallengeStore()

    with pytest.raises(ValueError):
        store.issue("unknown", "session-a")


@pytest.mark.parametrize("ttl", [0, -1, 301])
def test_invalid_lifetime(ttl):

    with pytest.raises(ValueError):
        ChallengeStore(ttl=ttl)


@pytest.mark.parametrize("capacity", [0, -1, 10001])
def test_invalid_capacity(capacity):

    with pytest.raises(ValueError):
        ChallengeStore(capacity=capacity)


def test_unicode_session_binding():
    store = ChallengeStore()

    i, value = store.issue("registration", "کورد")

    assert store.consume(
        i, "registration", "کورد"
    ) == value


def test_consumed_capacity_released():
    store = ChallengeStore(capacity=1)

    i, value = store.issue("authentication", "session-a")

    assert store.consume(
        i, "authentication", "session-a"
    ) == value

    store.issue("authentication", "session-b")
