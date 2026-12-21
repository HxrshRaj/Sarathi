"""In-process stand-in for the Redis run-event bus, cancel flags and rate-limit buckets.

Used when REDIS_URL is empty: the single-process free deploy, where the API runs jobs in
a background thread (QUEUE_BACKEND=inline). The worker thread publishes with `publish()`;
the API's SSE handlers read `history()` and then `subscribe()` on the event loop. Nothing
here survives a restart, which is fine: persisted agent_steps stay the source of truth.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections import defaultdict
from collections.abc import AsyncIterator

_REPLAY_MAX = 2000
_REPLAY_TTL_S = 60 * 60 * 6

_lock = threading.Lock()
_history: dict[str, list[str]] = defaultdict(list)
_touched: dict[str, float] = {}
_subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]]] = defaultdict(
    list
)
_flags: dict[str, float] = {}  # key -> expiry (monotonic)


def _expire_old(now: float) -> None:
    for run_id in [r for r, t in _touched.items() if now - t > _REPLAY_TTL_S]:
        _history.pop(run_id, None)
        _touched.pop(run_id, None)


def publish(run_id: str, payload: str) -> None:
    """Thread-safe: callable from the worker thread or the event loop."""
    now = time.monotonic()
    with _lock:
        _expire_old(now)
        items = _history[run_id]
        items.append(payload)
        del items[:-_REPLAY_MAX]
        _touched[run_id] = now
        subscribers = list(_subscribers.get(run_id, ()))
    for loop, queue in subscribers:
        with contextlib.suppress(RuntimeError):  # the subscriber's loop has closed
            loop.call_soon_threadsafe(queue.put_nowait, payload)


def history(run_id: str) -> list[str]:
    with _lock:
        return list(_history.get(run_id, ()))


async def subscribe(run_id: str) -> AsyncIterator[str]:
    queue: asyncio.Queue[str] = asyncio.Queue()
    entry = (asyncio.get_running_loop(), queue)
    with _lock:
        _subscribers[run_id].append(entry)
    try:
        while True:
            yield await queue.get()
    finally:
        with _lock:
            subs = _subscribers.get(run_id, [])
            if entry in subs:
                subs.remove(entry)
            if not subs:
                _subscribers.pop(run_id, None)


def set_flag(key: str, ttl_s: int) -> None:
    with _lock:
        _flags[key] = time.monotonic() + ttl_s


def get_flag(key: str) -> bool:
    with _lock:
        expiry = _flags.get(key)
        if expiry is None:
            return False
        if expiry < time.monotonic():
            _flags.pop(key, None)
            return False
        return True


class TokenBuckets:
    """Same semantics as the Redis Lua bucket in app.ratelimit, for one process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[float, float]] = {}

    def take(self, key: str, capacity: int, refill_per_s: float) -> bool:
        now = time.monotonic()
        with self._lock:
            tokens, ts = self._buckets.get(key, (float(capacity), now))
            tokens = min(capacity, tokens + (now - ts) * refill_per_s)
            allowed = tokens >= 1
            if allowed:
                tokens -= 1
            self._buckets[key] = (tokens, now)
            if len(self._buckets) > 50_000:  # bound memory under abuse
                self._buckets.clear()
            return allowed

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


buckets = TokenBuckets()


def reset() -> None:
    """Test helper."""
    with _lock:
        _history.clear()
        _touched.clear()
        _subscribers.clear()
        _flags.clear()
    buckets.reset()
