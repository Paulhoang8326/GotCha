from collections import OrderedDict, deque
from time import monotonic

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class LimitInputBody:
    """Cap both ordinary and streamed request bodies before JSON parsing."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.windows = OrderedDict()

    def retry_after(self, client, group, maximum):
        now = monotonic()
        while self.windows and next(iter(self.windows.values()))[0] <= now:
            self.windows.popitem(last=False)
        key = (client, group)
        if key not in self.windows:
            if len(self.windows) >= 4096:
                return 60
            self.windows[key] = [now + 60, 0]
        window = self.windows[key]
        if window[1] >= maximum:
            return max(1, int(window[0] - now) + 1)
        window[1] += 1
        return 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        limit = {
            "/analyze": 512 * 1024,
            "/agent/preview": 512 * 1024,
            "/agent/case": 512 * 1024,
            "/agent/follow-up": 16 * 1024,
            "/agent/reset": 16 * 1024,
            "/intent/confirm": 16 * 1024,
            "/payment/check": 16 * 1024,
            "/sandbox/reset": 16 * 1024,
            "/sandbox/session": 16 * 1024,
            "/sandbox/consent": 16 * 1024,
            "/sandbox/analyze": 512 * 1024,
        }.get(scope["path"].rstrip("/"))
        if limit is None:
            await self.app(scope, receive, send)
            return

        path = scope["path"].rstrip("/")
        group = "analysis" if path in {"/analyze", "/sandbox/analyze", "/agent/case", "/agent/follow-up"} else "actions"
        retry = self.retry_after((scope.get("client") or ("unknown",))[0], group, 12 if group == "analysis" else 120)
        if retry:
            response = JSONResponse(
                {"detail": {"code": "rate_limited", "message": "Bạn thao tác quá nhanh. Hãy thử lại sau một phút."}},
                status_code=429, headers={"Retry-After": str(retry), "Cache-Control": "no-store"},
            )
            await response(scope, receive, send)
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
