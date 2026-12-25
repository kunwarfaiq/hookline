"""Things routes need from the request."""
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..errors import Unauthorized
from ..services.rate_limit import ip_key

_bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str:
    """The visitor's address. X-Forwarded-For is ignored unless we run behind our own proxy,
    because anyone can send that header and pretend to be a new visitor each time."""
    if request.app.state.settings.trust_proxy_headers:
        # The last entry is the one our proxy added. Earlier ones came from the client.
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        if forwarded:
            return forwarded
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
