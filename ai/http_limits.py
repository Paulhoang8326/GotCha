from collections import deque

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class LimitInputBody:
    """Cap both ordinary and streamed request bodies before JSON parsing."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        limit = {
            "/analyze": 512 * 1024,
            "/transcribe": 14 * 1024 * 1024,
            "/intent/confirm": 16 * 1024,
            "/payment/check": 16 * 1024,
            "/sandbox/session": 16 * 1024,
            "/sandbox/consent": 16 * 1024,
            "/sandbox/analyze": 512 * 1024,
        }.get(scope["path"].rstrip("/"))
        if limit is None:
            await self.app(scope, receive, send)
            return

        oversize = JSONResponse(
            {"detail": {"code": "input_too_large", "message": "Dữ liệu gửi lên vượt giới hạn dung lượng."}},
            status_code=413,
            headers={"Cache-Control": "no-store"},
        )
        length = dict(scope.get("headers", [])).get(b"content-length", b"")
        if length.isdigit() and (len(length) > 12 or int(length) > limit):
            await oversize(scope, receive, send)
            return

        pending = deque()
        total = 0
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            total += len(event.get("body", b""))
            if total > limit:
                await oversize(scope, receive, send)
                return
            pending.append(event)
            if not event.get("more_body", False):
                break

        async def replay() -> dict:
            return pending.popleft() if pending else await receive()

        await self.app(scope, replay, send)
