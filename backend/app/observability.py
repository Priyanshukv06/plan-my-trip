"""Bounded per-route counters and request correlation without user data."""

import json
import logging
import time
from collections import defaultdict
from contextvars import ContextVar
from uuid import uuid4

request_id = ContextVar("request_id", default="-")
logger = logging.getLogger(__name__)


class Metrics:
    def __init__(self):
        self.requests = defaultdict(lambda: {"count": 0, "errors": 0, "total_ms": 0.0})


class RequestMetricsMiddleware:
    def __init__(self, app, metrics):
        self.app, self.metrics = app, metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        identifier = uuid4().hex
        token = request_id.set(identifier)
        started, status, sent, finished = time.monotonic(), 500, False, False

        async def wrapped(message):
            nonlocal status, sent, finished
            if message["type"] == "http.response.start":
                sent, status = True, message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", identifier.encode()),
                ]
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                finished = True
            await send(message)

        try:
            await self.app(scope, receive, wrapped)
        except Exception as exc:
            logger.error("request failed: id=%s type=%s", identifier, type(exc).__name__)
            if not sent:
                body = json.dumps(
                    {
                        "error": {
                            "code": "internal_error",
                            "message": "Something went wrong on our side.",
                        }
                    }
                ).encode()
                await wrapped(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await wrapped({"type": "http.response.body", "body": body})
            elif not finished:
                # Headers are committed; ending the body makes clients detect an incomplete stream.
                await send({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            key = route if route != "unmatched" else "unmatched"
            counter = self.metrics.requests[key]
            counter["count"] += 1
            counter["errors"] += int(status >= 400)
            counter["total_ms"] += round((time.monotonic() - started) * 1000, 2)
            request_id.reset(token)
