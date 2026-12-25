"""The owner API: accounts, widgets, submissions, stats. Everything but signup and login needs a token."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from .deps import SubmissionId, TenantId, Token, WidgetId, limit_logins
from .schemas import Login, Signup, WidgetBody

router = APIRouter(prefix="/api")

WidgetFilter = Annotated[str | None, Query(pattern="^[a-z0-9_]{1,60}$")]


@router.post("/auth/signup", status_code=201, tags=["account"], dependencies=[Depends(limit_logins)])
def signup(body: Signup, request: Request):
    return request.app.state.accounts.signup(body.name, body.email, body.password)


@router.post("/auth/login", tags=["account"], dependencies=[Depends(limit_logins)])
def login(body: Login, request: Request):
    return request.app.state.accounts.login(body.email, body.password)


@router.post("/auth/logout", status_code=204, tags=["account"])
def logout(token: Token, _: TenantId, request: Request):
    request.app.state.accounts.logout(token)


@router.post("/widgets", status_code=201, tags=["widgets"])
def create_widget(body: WidgetBody, tenant_id: TenantId, request: Request):
    return request.app.state.widgets.create(tenant_id, body.model_dump())


@router.get("/widgets", tags=["widgets"])
def list_widgets(tenant_id: TenantId, request: Request):
    return {"widgets": request.app.state.widgets.list(tenant_id)}


@router.get("/widgets/{widget_id}", tags=["widgets"])
def get_widget(widget_id: WidgetId, tenant_id: TenantId, request: Request):
    return request.app.state.widgets.get(tenant_id, widget_id)


@router.put("/widgets/{widget_id}", tags=["widgets"])
def replace_widget(widget_id: WidgetId, body: WidgetBody, tenant_id: TenantId, request: Request):
    return request.app.state.widgets.update(tenant_id, widget_id, body.model_dump())


@router.delete("/widgets/{widget_id}", status_code=204, tags=["widgets"])
def delete_widget(widget_id: WidgetId, tenant_id: TenantId, request: Request):
    """Deletes the widget and every submission it collected."""
    request.app.state.widgets.delete(tenant_id, widget_id)


@router.get("/widgets/{widget_id}/snippet", tags=["widgets"])
def get_snippet(widget_id: WidgetId, tenant_id: TenantId, request: Request):
    return {"snippet": request.app.state.widgets.get(tenant_id, widget_id)["snippet"]}


@router.get("/submissions", tags=["submissions"])
def list_submissions(
    tenant_id: TenantId,
    request: Request,
    widget_id: WidgetFilter = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
):
    """Newest first."""
    return request.app.state.submissions.list(tenant_id, widget_id, limit, offset)


@router.get("/submissions/{submission_id}", tags=["submissions"])
def get_submission(submission_id: SubmissionId, tenant_id: TenantId, request: Request):
    return request.app.state.submissions.get(tenant_id, submission_id)


@router.get("/stats", tags=["submissions"])
def get_stats(
    tenant_id: TenantId,
    request: Request,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    widget_id: WidgetFilter = None,
):
    """Submissions per day, per widget and per country, plus spam blocked and failed emails."""
    return request.app.state.stats.summary(tenant_id, days, widget_id)
