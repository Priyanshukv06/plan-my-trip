"""Abuse protection for a public deployment: per-client sliding-window limits and a global
daily cap on LLM calls (the thing that costs money).

State is in memory, which fits the single-instance EC2 deployment; with several instances this
would move to Redis or Postgres. The client address comes from `request.client`, which uvicorn
fills from X-Forwarded-For only when started with --proxy-headers behind a trusted proxy
(nginx), so clients can't spoof their way around the limits.
"""

import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, date, datetime

from app.config import Settings


class RateLimitExceededError(Exception):
    def __init__(self, retry_after: int, scope: str) -> None:
        super().__init__(f"rate limit exceeded ({scope})")
        self.retry_after = max(1, retry_after)
        self.scope = scope


class SlidingWindowLimiter:
    """At most `limit` hits per `window` seconds per key. A limit of 0 disables it."""

    MAX_KEYS = 10_000

    def __init__(
        self, limit: int, window: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit, self.window, self._clock = limit, window, clock
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str, *, record: bool = True) -> float | None:
        """Record a hit. Returns None if allowed, else seconds until the next hit is allowed."""
        if self.limit <= 0:
            return None
        now = self._clock()
        if key not in self._hits and len(self._hits) >= self.MAX_KEYS:
            self._prune(now)
            if len(self._hits) >= self.MAX_KEYS:
                return self.window  # fail closed instead of evicting active abuse limits
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return hits[0] + self.window - now
        if record:
            hits.append(now)
        return None

    def _prune(self, now: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.window]:
            del self._hits[key]


class DailyCap:
    """At most `limit` events per UTC day across everyone. 0 disables it."""

    def __init__(self, limit: int, today: Callable[[], date] = lambda: datetime.now(UTC).date()):
        self.limit, self._today = limit, today
        self._day, self._count = today(), 0

    def check(self) -> float | None:
        if self.limit <= 0:
            return None
        current = self._today()
        if current != self._day:
            self._day, self._count = current, 0
        if self._count >= self.limit:
            now = datetime.now(UTC)
            midnight = datetime.combine(now.date(), datetime.min.time(), UTC).timestamp() + 86400
            return midnight - now.timestamp()
        self._count += 1
        return None


class Limits:
    def __init__(self, settings: Settings) -> None:
        self.llm_minute = SlidingWindowLimiter(settings.rate_limit_llm_per_minute, 60)
        self.llm_day = SlidingWindowLimiter(settings.rate_limit_llm_per_day, 86_400)
        self.llm_global = DailyCap(settings.llm_daily_cap)
        self.other_minute = SlidingWindowLimiter(settings.rate_limit_other_per_minute, 60)

    def check_llm(self, client: str) -> None:
        for scope, limiter in (
            ("per_minute", self.llm_minute),
            ("per_day", self.llm_day),
        ):
            retry = limiter.check(client, record=False)
            if retry is not None:
                raise RateLimitExceededError(round(retry), scope)
        self.llm_minute.check(client)
        self.llm_day.check(client)

    def check_other(self, client: str) -> None:
        retry = self.other_minute.check(client)
        if retry is not None:
            raise RateLimitExceededError(round(retry), "per_minute")
