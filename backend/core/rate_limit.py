"""In-memory rate limiting / cooldowns (single-instance friendly, no paid SaaS).

Two primitives:
- SlidingWindowLimiter: N requests per rolling window (e.g. booking spam).
- CooldownRegistry: at most one action per key per N seconds (Call Waiter, etc.)
"""

import asyncio
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._ops = 0

    async def check(self, key: str, limit: int, window_seconds: float) -> Tuple[bool, float]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        async with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False, max(0.0, window_seconds - (now - hits[0]))
            hits.append(now)
            self._ops += 1
            if self._ops % 500 == 0:
                self._prune(now)
            return True, 0.0

    def _prune(self, now: float) -> None:
        for key in list(self._hits.keys()):
            hits = self._hits[key]
            if not hits:
                self._hits.pop(key, None)
            elif now - hits[-1] > 3600:
                self._hits.pop(key, None)


limiter = SlidingWindowLimiter()


async def rate_limit(key: str, limit: int, window_seconds: float) -> Tuple[bool, float]:
    return await limiter.check(key, limit, window_seconds)


class CooldownRegistry:
    def __init__(self) -> None:
        self._last: Dict[str, float] = {}

    def check(self, key: str, seconds: float) -> Tuple[bool, float]:
        """Return (allowed, retry_after_seconds) and record the hit when allowed."""
        now = time.monotonic()
        last = self._last.get(key)
        if last is not None:
            elapsed = now - last
            if elapsed < seconds:
                return False, seconds - elapsed
        self._last[key] = now
        return True, 0.0

    def remaining(self, key: str, seconds: float) -> float:
        last = self._last.get(key)
        if last is None:
            return 0.0
        return max(0.0, seconds - (time.monotonic() - last))

    def reset(self, key: str) -> None:
        self._last.pop(key, None)


cooldowns = CooldownRegistry()
