"""Rejects oversized request bodies before anything parses them (413)."""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send


def _too_large() -> tuple[dict, bytes]:
    body = json.dumps(
        {"error": {"code": "request_too_large", "message": "The request is too large."}}
    ).encode()
    start = {
        "type": "http.response.start",
        "status": 413,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ],
    }
    return start, body


class BodySizeLimitMiddleware:
    """Checks Content-Length up front, and counts bytes for chunked bodies without one."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self.max_bytes <= 0:
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            start, body = _too_large()
            await send(start)
            await send({"type": "http.response.body", "body": body})
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLargeError
            return message

        try:
            await self.app(scope, limited_receive, send)
        except BodyTooLargeError:
            start, body = _too_large()
            await send(start)
            await send({"type": "http.response.body", "body": body})


class BodyTooLargeError(Exception):
    pass
