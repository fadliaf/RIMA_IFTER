"""In-memory Sliding-Window Rate Limiter for R.I.M.A. IFTER."""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

    def allow(self, category: str, key: str, max_requests: int, window_seconds: float) -> Tuple[bool, float]:
        """Periksa apakah request diizinkan; mengembalikan (allowed, retry_after_seconds)."""
        now = time.monotonic()
        bucket_key = (category, key)
        with self._lock:
            q = self._buckets[bucket_key]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(0.1, window_seconds - (now - q[0]))
                return False, retry_after
            q.append(now)
            return True, 0.0

    def reset(self, category: Optional[str] = None) -> None:
        with self._lock:
            if category is None:
                self._buckets.clear()
            else:
                for k in [k for k in self._buckets if k[0] == category]:
                    del self._buckets[k]


rate_limiter = SlidingWindowRateLimiter()
