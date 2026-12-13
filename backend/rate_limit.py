"""In-memory, two-layer rate limiting for every judge/LLM-costing call.

- per client: RATE_LIMIT_PER_CLIENT_PER_HOUR in a sliding 1-hour window
- global:     RATE_LIMIT_GLOBAL_DAILY in a sliding 24-hour window, shared by everyone

In-memory on purpose: fine for one instance, resets on redeploy, and is not
shared between horizontally scaled instances (swap for Redis if you scale out).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

HOUR = 3600.0
DAY = 86400.0


class RateLimitExceeded(Exception):
    def __init__(self, message: str, retry_after_s: int):
        super().__init__(message)
        self.retry_after_s = retry_after_s


class RateLimiter:
    def __init__(self, per_client_per_hour: int, global_daily: int, clock=time.monotonic):
        self.per_client_per_hour = per_client_per_hour
        self.global_daily = global_daily
        self._clock = clock
        self._lock = threading.Lock()
        self._clients: dict[str, deque[float]] = defaultdict(deque)
        self._global: deque[float] = deque()

    def _prune(self, now: float, client_key: str) -> deque[float]:
        q = self._clients[client_key]
        while q and now - q[0] >= HOUR:
            q.popleft()
        while self._global and now - self._global[0] >= DAY:
            self._global.popleft()
        return q

    def remaining(self, client_key: str) -> dict:
        with self._lock:
            now = self._clock()
            q = self._prune(now, client_key)
            return {
                "client_remaining": max(0, self.per_client_per_hour - len(q)),
                "client_limit_per_hour": self.per_client_per_hour,
                "global_remaining": max(0, self.global_daily - len(self._global)),
                "global_limit_per_day": self.global_daily,
            }

    def check_and_record(self, client_key: str) -> None:
        self.check_and_record_many(client_key, 1)

    def check_and_record_many(self, client_key: str, n: int) -> None:
        """Atomically reserve n units, or reserve nothing and raise.

        A batch either has room for every case before any case runs, or is
        rejected outright - never a partial run that burns quota for nothing.
        """
        if n <= 0:
            return
        with self._lock:
            now = self._clock()
            q = self._prune(now, client_key)
            client_left = self.per_client_per_hour - len(q)
            if client_left < n:
                retry = int(HOUR - (now - q[0])) + 1 if q else int(HOUR)
                raise RateLimitExceeded(
                    f"Rate limit: this needs {n} evaluation(s), you have {max(0, client_left)} left this hour "
                    f"(limit {self.per_client_per_hour}/hour).",
                    retry,
                )
            global_left = self.global_daily - len(self._global)
            if global_left < n:
                retry = int(DAY - (now - self._global[0])) + 1 if self._global else int(DAY)
                raise RateLimitExceeded(
                    f"Daily capacity reached: this needs {n} evaluation(s), {max(0, global_left)} left today "
                    f"across all visitors.",
                    retry,
                )
            for _ in range(n):
                q.append(now)
                self._global.append(now)
