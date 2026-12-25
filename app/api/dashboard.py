"""The dashboard page. It has no data of its own: it calls the owner API like any other client."""
from fastapi import APIRouter
from fastapi.responses import FileResponse

from ..services.delivery import STATIC

router = APIRouter(include_in_schema=False)

HEADERS = {
    # The page shows text typed by strangers. It is only ever inserted as text, and if that ever
    # went wrong, this policy still stops the browser from running it.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self';"
    " base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


@router.get("/dashboard")
def page():
    return FileResponse(STATIC / "dashboard.html", headers=HEADERS)


@router.get("/dashboard.js")
def script():
    return FileResponse(STATIC / "dashboard.js", media_type="text/javascript", headers=HEADERS)


@router.get("/dashboard.css")
def style():
    return FileResponse(STATIC / "dashboard.css", media_type="text/css", headers=HEADERS)
