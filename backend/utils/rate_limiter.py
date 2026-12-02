import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict
from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter per client IP and route bucket."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._hits) > 5000:
                stale_keys = [k for k, v in self._hits.items() if not v or v[-1] < cutoff]
                for k in stale_keys:
                    del self._hits[k]
            dq = self._hits[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            dq.append(now)


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
ai_rate_limiter = SlidingWindowRateLimiter(max_requests=40, window_seconds=60)


def rate_limit_auth(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    auth_rate_limiter.check(f"auth:{client_ip}")


def rate_limit_ai(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    ai_rate_limiter.check(f"ai:{client_ip}")
