"""The public API, called from websites we do not control. No auth, so trust nothing."""
import hashlib
import json
import re
from typing import Annotated

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, Field

from ..errors import NotFound
from ..services.rate_limit import ip_key
from .deps import WidgetId, client_ip
from .errors import error_response
from .schemas import Body, storable

router = APIRouter()

IDEMPOTENCY_KEY = r"^[A-Za-z0-9_-]{8,100}$"
SafeText = Annotated[str, AfterValidator(storable)]


# How long browsers may reuse each file without asking us again.
BUNDLE_CACHE = "public, max-age=31536000, immutable"  # a year: its address changes with its content
LOADER_CACHE = "public, max-age=300"  # how soon a new release reaches every site
CONFIG_CACHE = "public, max-age=60"  # how soon an owner's edit is visible


def cached(request: Request, body: bytes, media_type: str, cache_control: str) -> Response:
    """Answer with cache headers, or with an empty 304 if the browser already has this exact version."""
    etag = f'"{hashlib.sha256(body).hexdigest()[:16]}"'
    headers = {"Cache-Control": cache_control, "ETag": etag, "X-Content-Type-Options": "nosniff"}
    known = [tag.strip().removeprefix("W/") for tag in request.headers.get("if-none-match", "").split(",")]
    if etag in known:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type=media_type, headers=headers)


@router.head("/widget.js", include_in_schema=False)
@router.get("/widget.js", tags=["public"])
async def loader(request: Request, id: str = ""):
    """What the embed snippet points at: a tiny script that loads the current bundle."""
    return cached(request, request.app.state.scripts.loader, "text/javascript", LOADER_CACHE)


@router.head("/assets/{name}", include_in_schema=False)
@router.get("/assets/{name}", tags=["public"])
async def bundle(name: str, request: Request):
    scripts = request.app.state.scripts
    if not re.fullmatch(r"widget\.[0-9a-f]{10}\.js", name):
        raise NotFound("No such file.")
    # Just after a release, a cached loader may still ask for the old bundle. Give it the current
    # one so the widget keeps working, but do not let that be cached under the old address.
    cache = BUNDLE_CACHE if name == scripts.bundle_name else LOADER_CACHE
    return cached(request, scripts.bundle, "text/javascript", cache)


@router.head("/widgets/{widget_id}/config", include_in_schema=False)
@router.get("/widgets/{widget_id}/config", tags=["public"])
def widget_config(widget_id: WidgetId, request: Request):
    config = request.app.state.widgets.public_config(widget_id)
    body = json.dumps(config, separators=(",", ":"), ensure_ascii=False).encode()
    return cached(request, body, "application/json", CONFIG_CACHE)


class SubmissionBody(Body):
    widget_id: Annotated[str, Field(pattern=r"^wgt_[a-z0-9_]{1,40}$")]
    fields: Annotated[dict[SafeText, SafeText], Field(max_length=20)]


class SubmissionHeaders(Body):
    idempotency_key: Annotated[str | None, Field(alias="Idempotency-Key", pattern=IDEMPOTENCY_KEY)] = None


@router.post(
    "/submissions",
    status_code=201,
    tags=["public"],
    openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"schema": SubmissionBody.model_json_schema()}}}
    },
)
async def submit(request: Request):
    """Store one form submission. Send an `Idempotency-Key` header to make retries safe."""
    # First, so that a flood of junk costs almost nothing to turn away.
    ip = client_ip(request)
    request.app.state.visitor_limit.check(ip_key(ip))

    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return error_response(415, "unsupported_media_type", "Send the submission as application/json.")
    try:
        payload = json.loads(await request.body())
    except (ValueError, RecursionError):  # bad syntax, bad encoding, or nested thousands deep
        return error_response(400, "invalid_json", "The request body is not valid JSON.")

    headers = SubmissionHeaders.model_validate({"Idempotency-Key": request.headers.get("idempotency-key")})
    body = SubmissionBody.model_validate(payload)
    receipt = await request.app.state.submissions.submit(
        body.widget_id,
        body.fields,
        ip,
        origin=request.headers.get("origin", "")[:200] or None,
        idempotency_key=headers.idempotency_key,
    )
    return JSONResponse({"id": receipt.id, "status": "received"}, status_code=200 if receipt.replayed else 201)
