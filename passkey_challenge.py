"""Bounded, single-use WebAuthn challenges.

Development component only. No live account integration.
"""

import secrets
import threading
import time

from dataclasses import dataclass


@dataclass(frozen=True)
class Challenge:
    value: bytes
    purpose: str
    binding: str
    expires_at: float


class ChallengeStore:

    def __init__(self, ttl=120, capacity=2048, clock=None):

        if not isinstance(ttl, int) or not 1 <= ttl <= 300:
            raise ValueError("Invalid challenge lifetime")

        if not isinstance(capacity, int) or not 1 <= capacity <= 10000:
            raise ValueError("Invalid capacity")

        self._ttl = ttl
        self._capacity = capacity
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._entries = {}

    @staticmethod
    def _validate_context(purpose, binding):

        if purpose not in ("registration", "authentication"):
            raise ValueError("Invalid purpose")

        if not isinstance(binding, str) or not 1 <= len(binding) <= 256:
            raise ValueError("Invalid session binding")

    def issue(self, purpose, binding):

        self._validate_context(purpose, binding)

        with self._lock:

            now = self._clock()

            expired = [
                key for key, entry in self._entries.items()
                if entry.expires_at <= now
            ]

            for key in expired:
                del self._entries[key]

            if len(self._entries) >= self._capacity:
                raise RuntimeError("Challenge capacity reached")

            identifier = secrets.token_urlsafe(32)

            while identifier in self._entries:
                identifier = secrets.token_urlsafe(32)

            value = secrets.token_bytes(32)

            self._entries[identifier] = Challenge(
                value=value,
                purpose=purpose,
                binding=binding,
                expires_at=now + self._ttl
            )

            return identifier, value

    def consume(self, identifier, purpose, binding):

        self._validate_context(purpose, binding)

        if not isinstance(identifier, str) or len(identifier) != 43:
            return None

        with self._lock:

            entry = self._entries.get(identifier)

            if entry is None:
                return None

            if entry.expires_at <= self._clock():
                del self._entries[identifier]
                return None

            if entry.purpose != purpose:
                return None

            if not secrets.compare_digest(
                entry.binding.encode("utf-8"),
                binding.encode("utf-8")
            ):
                return None

            del self._entries[identifier]

            return entry.value
