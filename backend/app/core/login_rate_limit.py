"""Process-local sliding-window limit for login attempts."""

from collections import OrderedDict, deque
from math import ceil
from threading import Lock
from time import monotonic

_WINDOW_SECONDS = 60.0
_MAX_TRACKED_KEYS = 4096


class LoginRateLimiter:
    def __init__(self) -> None:
        self._attempts: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()
        self._lock = Lock()

    def check(self, ip_address: str, email: str, limit: int) -> int | None:
        now = monotonic()
        key = (ip_address, email.strip().casefold())
        with self._lock:
            attempts = self._attempts.get(key)
            if attempts is not None:
                while attempts and attempts[0] <= now - _WINDOW_SECONDS:
                    attempts.popleft()
                if not attempts:
                    del self._attempts[key]
                    attempts = None

            if attempts is None:
                if len(self._attempts) >= _MAX_TRACKED_KEYS:
                    self._attempts.popitem(last=False)
                attempts = deque()
                self._attempts[key] = attempts
            else:
                self._attempts.move_to_end(key)

            if len(attempts) >= limit:
                return max(1, ceil(attempts[0] + _WINDOW_SECONDS - now))
            attempts.append(now)
            return None

    def clear(self) -> None:
        with self._lock:
            self._attempts.clear()


login_rate_limiter = LoginRateLimiter()
