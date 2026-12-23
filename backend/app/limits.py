"""Upload limits, so that one request cannot exhaust a small server."""

from fastapi import HTTPException
from fastapi.responses import JSONResponse

# A year of one person's bank rows is usually well under 500 KB.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 10_000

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
