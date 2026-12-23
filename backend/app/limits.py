"""Upload limits and quotas, so that one user cannot exhaust a small server."""

import threading
import time
from contextlib import contextmanager

from fastapi import HTTPException
from fastapi.responses import JSONResponse

# A year of one person's bank rows is usually well under 500 KB.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 10_000
MAX_ROWS_PER_USER = 50_000
IMPORTS_PER_MINUTE = 10

TOO_LARGE = "The file is too large. The limit is 2 MB."


class LimitBodySize:
    """Refuse a large request while it arrives, before the upload is parsed."""

    def __init__(self, app, max_bytes: int = MAX_UPLOAD_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > self.max_bytes:
            await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
            return

        received = 0

        # A request may come without Content-Length, so count the bytes as well.
        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:
                raise HTTPException(status_code=413, detail=TOO_LARGE)
            return message

        await self.app(scope, limited_receive, send)


class ImportGate:
    """One import at a time per user, and only a few per minute.

    Kept in memory, which is enough while the API runs as a single process.
    """

    def __init__(self, per_minute: int = IMPORTS_PER_MINUTE, clock=time.monotonic):
        self.per_minute = per_minute
        self.clock = clock
        self._lock = threading.Lock()
        self._recent: dict[str, list[float]] = {}
        self._busy: set[str] = set()

    @contextmanager
    def enter(self, user_id: str):
        with self._lock:
            now = self.clock()
            recent = [start for start in self._recent.get(user_id, []) if now - start < 60]
            if user_id in self._busy:
                raise _too_many("Another import is still running. Wait until it finishes.", 5)
            if len(recent) >= self.per_minute:
                wait = int(60 - (now - recent[0])) + 1
                raise _too_many(f"Too many imports. Try again in {wait} seconds.", wait)
            self._recent[user_id] = [*recent, now]
            self._busy.add(user_id)
        try:
            yield
        finally:
            with self._lock:
                self._busy.discard(user_id)

    def reset(self) -> None:
        with self._lock:
            self._recent.clear()
            self._busy.clear()


def _too_many(detail: str, retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=429, detail=detail, headers={"Retry-After": str(retry_after)}
    )
