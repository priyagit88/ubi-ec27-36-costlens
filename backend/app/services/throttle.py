"""Login throttling: too many wrong passwords from one place for one email, and the next try waits.

In memory and per process, which is right for a single API container. (Several API containers would each
count on their own: move this to the database or Redis then.) A successful login clears the count, and
entries older than the window are dropped, so memory stays small.
"""

import threading
import time
from collections import defaultdict, deque

from app.services.errors import RateLimitedError

IP_FAILURE_FACTOR = 4       # one address may fail this many times more than one email+address pair


class LoginThrottle:
    def __init__(self, max_failures: int, window_seconds: int):
        self.max, self.window = max_failures, window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()

    @staticmethod
    def _keys(email: str, ip: str) -> tuple[str, str]:
        return f"{ip}|{email.strip().lower()}", f"{ip}|*"

    def _recent(self, key: str, now: float) -> deque[float]:
        events = self._failures[key]
        while events and now - events[0] >= self.window:
            events.popleft()
        if not events:
            self._failures.pop(key, None)
        return events

    def check(self, email: str, ip: str) -> None:
        """Raise RateLimitedError when this email + address (or the address alone) is locked out."""
        now = time.monotonic()
        pair, address = self._keys(email, ip)
        with self._lock:
            for key, limit in ((pair, self.max), (address, self.max * IP_FAILURE_FACTOR)):
                events = self._recent(key, now)
                if len(events) >= limit:
                    wait = max(1, int(self.window - (now - events[0])) + 1)
                    raise RateLimitedError(f"Too many failed sign-ins. Try again in {wait} seconds.", wait)

    def failed(self, email: str, ip: str) -> None:
        now = time.monotonic()
        with self._lock:
            for key in self._keys(email, ip):
                self._failures[key].append(now)

    def succeeded(self, email: str, ip: str) -> None:
        with self._lock:
            self._failures.pop(self._keys(email, ip)[0], None)
