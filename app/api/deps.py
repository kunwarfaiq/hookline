"""Things routes need from the request."""
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..errors import Unauthorized

_bearer = HTTPBearer(auto_error=False)


def bearer_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str:
    if credentials is None:
        raise Unauthorized("Send your token as 'Authorization: Bearer <token>'.")
    return credentials.credentials


Token = Annotated[str, Depends(bearer_token)]


def current_tenant(request: Request, token: Token) -> str:
    return request.app.state.accounts.tenant_for(token)["id"]


TenantId = Annotated[str, Depends(current_tenant)]
