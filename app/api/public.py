"""The public API, called from websites we do not control. No auth, so trust nothing."""
import json
from typing import Annotated

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, Field

from ..services.rate_limit import ip_key
from .deps import client_ip
from .errors import error_response
from .schemas import Body, storable

router = APIRouter()

IDEMPOTENCY_KEY = r"^[A-Za-z0-9_-]{8,100}$"
SafeText = Annotated[str, AfterValidator(storable)]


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
