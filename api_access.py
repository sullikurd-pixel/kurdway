"""Loopback-only member API boundary shared by v1 and legacy route planning."""
import asyncio
from collections import Counter
from typing import Protocol
import json
import re
import secrets
import time
from contextlib import closing
from dataclasses import dataclass
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

import account
import admin
import database

MAX_BODY = 8192
CODES = {400: "invalid_request", 401: "session_required", 403: "access_denied",
         408: "request_timeout", 409: "review_required", 413: "body_too_large",
         415: "json_required", 422: "invalid_input", 429: "rate_limited",
         503: "service_unavailable"}


@dataclass(frozen=True)
class Principal:
    user_id: int
    expires: int


def boundary(request):
    h = request.headers
    if (len(h.getlist("host")) != 1 or len(h.getlist("origin")) > 1
            or any(k.startswith(("forwarded", "x-forwarded-", "x-real-ip")) for k in h)
            or h.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")
            or request.scope["query_string"]):
        raise HTTPException(403)
    admin.local(request)  # requires a matching Origin on every POST
    if h.get("origin") and h["origin"] != str(request.base_url).rstrip("/"):
        raise HTTPException(403)
    if ("authorization" in h or "x-api-key" in h or "x-role" in h or "x-user-id" in h
            or admin.COOKIE in request.cookies):
        raise HTTPException(403)


def principal(request):
    # Reject duplicate cookie names before the framework's last-value selection.
    values = [part.strip().partition("=")[2] for line in request.headers.getlist("cookie")
              for part in line.split(";") if part.strip().partition("=")[0].strip() == account.COOKIE]
    if len(values) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{43}", values[0]):
        raise HTTPException(401)
    if request.cookies.get(account.COOKIE) != values[0]:
        raise HTTPException(401)
    with closing(database.connect()) as conn:
        row = conn.execute("""
            SELECT u.id,s.expires FROM customer_sessions s JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=? AND s.expires>? AND u.blocked=0 AND u.role='user'
        """, (account.digest(values[0]), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401)
    return Principal(*row)


class Quota:
    """Process-local fixed windows. Never evict live entries to admit new identities."""
    def __init__(self, maximum, capacity=1024, seconds=60):
        self.maximum, self.capacity, self.seconds = maximum, capacity, seconds
        self.entries = {}
        self.lock = Lock()

    def charge(self, key):
        now = time.monotonic()
        with self.lock:
            end, used = self.entries.get(key, (0, 0))
            if now >= end:
                if len(self.entries) >= self.capacity:
                    self.entries = {k: v for k, v in self.entries.items() if v[0] > now}
                if key not in self.entries and len(self.entries) >= self.capacity:
                    raise HTTPException(429)
                end, used = now + self.seconds, 0
            if used >= self.maximum:
                raise HTTPException(429)
            self.entries[key] = end, used + 1


clients = Quota(120, 4)
members = Quota(30)
engine = Lock()


def unique_fields(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate field")
    return result


async def bounded(request):
    headers = request.headers
    lengths = headers.getlist("content-length")
    if (len(lengths) > 1 or (lengths and "transfer-encoding" in headers)
            or "content-encoding" in headers):
        raise HTTPException(400)
    if lengths and (not re.fullmatch(r"[0-9]{1,10}", lengths[0]) or int(lengths[0]) > MAX_BODY):
        raise HTTPException(413)
    data = bytearray()
    async with asyncio.timeout(5):
        async for part in request.stream():
            if len(data) + len(part) > MAX_BODY:
                raise HTTPException(413)
            data.extend(part)
    if lengths and int(lengths[0]) != len(data):
        raise HTTPException(400)
    if data:
        if request.method != "POST" or len(headers.getlist("content-type")) != 1 or (
                headers["content-type"].split(";")[0].strip().lower() != "application/json"):
            raise HTTPException(415)
        try:
            obj = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            raise HTTPException(422) from None
        if not isinstance(obj, dict) or (request.url.path.endswith("/logout") and obj):
            raise HTTPException(422)

    async def receive():
        return {"type": "http.request", "body": bytes(data), "more_body": False}
    return Request(request.scope, receive)


@dataclass(frozen=True)
class ApiSummary:
    """Only finite aggregate counts may cross a future integration boundary."""
    success: int
    denied: int
    throttled: int
    unavailable: int


class SummarySink(Protocol):
    def accept(self, summary: ApiSummary) -> None: ...


# No clients, credentials, network dispatch, timers or automated actions.
INTEGRATIONS: dict[str, SummarySink | None] = dict.fromkeys((
    "cloud", "automation", "ai", "knowledge", "live_intelligence", "monitoring"
))
_counts = Counter()
_counts_lock = Lock()


def summary():
    with _counts_lock:
        return ApiSummary(*(_counts[k] for k in ("success", "denied", "throttled", "unavailable")))


def record_status(status):
    key = ("success" if status < 400 else "throttled" if status == 429
           else "unavailable" if status >= 500 else "denied")
    with _counts_lock:
        _counts[key] += 1


class MemberRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def protected(request):
            rid = secrets.token_hex(12)
            try:
                boundary(request)
                clients.charge(request.client.host)
                request.state.member = await run_in_threadpool(principal, request)
                if self.path.endswith("/routes/plan"):
                    members.charge(request.state.member.user_id)
                response = await handler(await bounded(request))
            except Exception as exc:
                status = (exc.status_code if isinstance(exc, HTTPException) else
                          422 if isinstance(exc, RequestValidationError) else
                          408 if isinstance(exc, TimeoutError) else 503)
                if status not in CODES:
                    status = 503
                response = JSONResponse({"code": CODES[status], "detail": CODES[status],
                                         "request_id": rid}, status_code=status)
                if status == 429:
                    response.headers["Retry-After"] = "60"
            record_status(response.status_code)
            response.headers["X-Request-ID"] = rid
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
        return protected


router = APIRouter(prefix="/api/v1", route_class=MemberRoute)


@router.get("/session")
def session(request: Request):
    return {"version": 1, "role": "user", "expires": request.state.member.expires,
            "capabilities": ["session:read", "session:logout", "routes:plan"]}


@router.post("/logout")
def logout(request: Request):
    return account.logout(request)
