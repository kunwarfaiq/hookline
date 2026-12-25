"""Builds the app: settings, services, middleware, routes."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.gzip import GZipMiddleware

from .api import dashboard, errors, owner, public
from .api.middleware import BodyLimit, PublicCors
from .config import Settings
from .data.db import open_database
from .services import email
from .services.accounts import Accounts
from .services.delivery import WidgetScripts
from .services.geo import GeoLookup, Provider, read_ip_api, read_ipapi_co
from .services.notifications import Notifications
from .services.rate_limit import RateLimiter
from .services.stats import Stats
from .services.submissions import Submissions
from .services.widgets import Widgets


def choose_mailer(settings: Settings) -> email.SendEmail:
    if settings.email_mode == "console":
        return email.to_console
    if settings.email_mode == "fail":
        return email.always_fails
    if settings.email_mode == "smtp":
        return email.over_smtp(
            settings.smtp_host, settings.smtp_port, settings.email_from, settings.smtp_username, settings.smtp_password
        )
    raise ValueError(f"EMAIL_MODE must be console, smtp or fail, not {settings.email_mode!r}")


def create_app(settings: Settings | None = None, geo_transport=None) -> FastAPI:
    """`geo_transport` lets the tests answer the geo lookups themselves."""
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = open_database(settings)
    db.migrate()

    geo = GeoLookup(
        [
            Provider("ip-api.com", settings.geo_provider_a_url, read_ip_api),
            Provider("ipapi.co", settings.geo_provider_b_url, read_ipapi_co),
        ],
        settings.geo_timeout_seconds,
        settings.geo_local_test_ip,
        geo_transport,
    )

    notifications = Notifications(
        db, choose_mailer(settings), settings.notify_max_attempts, settings.notify_retry_seconds
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        worker = asyncio.create_task(notifications.run_forever())
        yield
        worker.cancel()
        await geo.close()

    app = FastAPI(title="Hookline", description="Embeddable widgets and lead capture.", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = db
    app.state.accounts = Accounts(db, settings.session_hours, settings.signups_open)
    app.state.notifications = notifications
    app.state.scripts = WidgetScripts()
    app.state.widgets = Widgets(db, settings.public_base_url)
    app.state.stats = Stats(db)
    app.state.login_limit = RateLimiter(settings.login_burst, settings.login_per_second)
    app.state.visitor_limit = RateLimiter(settings.ip_burst, settings.ip_per_second)
    app.state.submissions = Submissions(
        db, geo, RateLimiter(settings.widget_burst, settings.widget_per_second), on_stored=notifications.wake
    )

    errors.install(app)
    # The last one added runs first: CORS, compression, the size limit, the crash handler, then the routes.
    app.add_middleware(errors.UnhandledErrors)
    app.add_middleware(BodyLimit, max_bytes=settings.max_body_bytes, seconds=settings.body_timeout_seconds)
    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(PublicCors)

    @app.get("/health", tags=["service"])
    def health():
        return {"status": "ok"}

    app.include_router(owner.router)
    app.include_router(public.router)
    app.include_router(dashboard.router)
    return app
