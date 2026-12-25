"""One JSON shape for every error, and the only place that maps errors to status codes."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from .. import errors

log = logging.getLogger("hookline")

STATUS = {
    errors.Unauthorized: 401,
    errors.Forbidden: 403,
    errors.NotFound: 404,
    errors.Conflict: 409,
    errors.Invalid: 422,
    errors.RateLimited: 429,
}
HTTP_CODES = {404: "not_found", 405: "method_not_allowed"}


def error_response(status: int, code: str, message: str, fields: dict | None = None, headers: dict | None = None):
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    return JSONResponse({"error": error}, status_code=status, headers=headers)


def _app_error(_: Request, exc: errors.AppError):
    headers = None
    if isinstance(exc, errors.Unauthorized):
        headers = {"WWW-Authenticate": "Bearer"}
    elif isinstance(exc, errors.RateLimited):
        headers = {"Retry-After": str(exc.retry_after)}
    return error_response(STATUS[type(exc)], exc.code, exc.message, getattr(exc, "fields", None), headers)


def _http_error(_: Request, exc: HTTPException):
    return error_response(exc.status_code, HTTP_CODES.get(exc.status_code, "error"), str(exc.detail), headers=exc.headers)


def _bad_body(_: Request, exc: RequestValidationError | ValidationError):
    problems = exc.errors()
    if any(problem["type"] == "json_invalid" for problem in problems):
        return error_response(400, "invalid_json", "The request body is not valid JSON.")
    fields = {}
    for problem in problems:
        path = [str(part) for part in problem["loc"] if part not in ("body", "query", "path")]
        # The path can contain a key the client made up, so shorten it and replace broken unicode.
        name = ".".join(path)[:100].encode("utf-8", "replace").decode()
        fields[name or "body"] = problem["msg"].removeprefix("Value error, ")
    return error_response(422, "validation_failed", "Some values are missing or not allowed.", fields)


class UnhandledErrors:
    """Turns an unexpected crash into a plain JSON 500, and keeps the details in the log."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        started = False

        async def track(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception:
            if scope["type"] != "http" or started:
                raise
            log.exception("Unhandled error on %s %s", scope["method"], scope["path"])
            await error_response(500, "server_error", "Something went wrong on our side.")(scope, receive, send)


def install(app: FastAPI) -> None:
    app.add_exception_handler(errors.AppError, _app_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _bad_body)
    app.add_exception_handler(ValidationError, _bad_body)
