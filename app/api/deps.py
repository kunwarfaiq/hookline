"""Things routes need from the request."""
import re
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..errors import NotFound, Unauthorized
from ..services.rate_limit import ip_key

_bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str:
    """The visitor's address. Behind a proxy it arrives in a header, named by CLIENT_IP_HEADER.

    No header is believed unless that is set, because anyone can send one and pretend to be a new
    visitor each time. In a list, the last entry is the one the nearest proxy added itself.
    """
    header = request.app.state.settings.client_ip_header
    if header:
        address = request.headers.get(header, "").split(",")[-1].strip()
        if address:
            return address
    return request.client.host if request.client else "unknown"


def limit_logins(request: Request) -> None:
    """Slows down password guessing, and stops people using our slow hash to eat our CPU."""
    request.app.state.login_limit.check(ip_key(client_ip(request)))


def bearer_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str:
    if credentials is None:
        raise Unauthorized("Send your token as 'Authorization: Bearer <token>'.")
    return credentials.credentials


Token = Annotated[str, Depends(bearer_token)]


def current_tenant(request: Request, token: Token) -> str:
    return request.app.state.accounts.tenant_for(token)["id"]


TenantId = Annotated[str, Depends(current_tenant)]


def _id_in_path(value: str) -> str:
    """Nothing we create has an id like this, so say so without asking the database."""
    if not re.fullmatch(r"[a-z0-9_]{1,60}", value):
        raise NotFound("Not found.")
    return value


def _widget_id(widget_id: str) -> str:
    return _id_in_path(widget_id)


def _submission_id(submission_id: str) -> str:
    return _id_in_path(submission_id)


WidgetId = Annotated[str, Depends(_widget_id)]
SubmissionId = Annotated[str, Depends(_submission_id)]
