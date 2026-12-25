"""Middleware for traffic from the open internet: CORS on public paths, and a request size limit."""
import asyncio

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response

from .errors import error_response

PUBLIC_PATHS = ("/submissions", "/widget.js")
PUBLIC_PREFIXES = ("/widgets/", "/assets/")


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


class PublicCors:
    """Any website may call the public paths. The owner API gets no CORS headers at all.

    "*" is safe here because the public endpoints use no cookies or tokens. This wraps everything
    else, so error responses carry the headers too: without them the browser would hide a 413 or
    429 from our widget and report a vague "network error".
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not is_public(scope["path"]):
            return await self.app(scope, receive, send)

        if scope["method"] == "OPTIONS" and "access-control-request-method" in Headers(scope=scope):
            allowed = "POST" if scope["path"] == "/submissions" else "GET"
            preflight = Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": f"{allowed}, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, Idempotency-Key",
                    "Access-Control-Max-Age": "600",
                },
            )
            return await preflight(scope, receive, send)

        async def send_with_cors(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Access-Control-Allow-Origin"] = "*"
                headers["Access-Control-Expose-Headers"] = "Retry-After"
                headers["Cross-Origin-Resource-Policy"] = "cross-origin"
            await send(message)

        await self.app(scope, receive, send_with_cors)


class BodyLimit:
    """Reads the body up front and stops as soon as it is too big or too slow.

    Content-Length is checked first because it is free, but a client can leave it out or lie,
    so the bytes that really arrive are counted as well.
    """

    def __init__(self, app, max_bytes: int, seconds: float):
        self.app = app
        self.max_bytes = max_bytes
        self.seconds = seconds

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)

        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > self.max_bytes:
            return await self._too_big()(scope, receive, send)

        body = b""
        try:
            async with asyncio.timeout(self.seconds):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body += message.get("body", b"")
                    if len(body) > self.max_bytes:
                        return await self._too_big()(scope, receive, send)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            slow = error_response(408, "too_slow", "The request took too long to arrive.", headers={"Connection": "close"})
            return await slow(scope, receive, send)

        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)

    def _too_big(self):
        return error_response(
            413, "too_large", f"The request body may be at most {self.max_bytes} bytes.", headers={"Connection": "close"}
        )
