"""Builds the app: settings, services, middleware, routes."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api import errors, owner, public
from .api.middleware import BodyLimit, PublicCors
from .config import Settings
from .data.db import Database
from .services.accounts import Accounts
from .services.geo import GeoLookup, Provider, read_ip_api, read_ipapi_co
from .services.rate_limit import RateLimiter
from .services.submissions import Submissions
from .services.widgets import Widgets


def create_app(settings: Settings | None = None, geo_transport=None) -> FastAPI:
    """`geo_transport` lets the tests answer the geo lookups themselves."""
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = Database(settings.database_path)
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

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await geo.close()

    app = FastAPI(title="Hookline", description="Embeddable widgets and lead capture.", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = db
    app.state.accounts = Accounts(db, settings.session_hours)
    app.state.widgets = Widgets(db, settings.public_base_url)
    app.state.login_limit = RateLimiter(settings.login_burst, settings.login_per_second)
    app.state.visitor_limit = RateLimiter(settings.ip_burst, settings.ip_per_second)
    app.state.submissions = Submissions(
        db, geo, RateLimiter(settings.widget_burst, settings.widget_per_second)
    )

    errors.install(app)
    # The last one added runs first: CORS, then the size limit, then the crash handler, then the routes.
    app.add_middleware(errors.UnhandledErrors)
    app.add_middleware(BodyLimit, max_bytes=settings.max_body_bytes, seconds=settings.body_timeout_seconds)
    app.add_middleware(PublicCors)

    @app.get("/health", tags=["service"])
    def health():
        return {"status": "ok"}

    app.include_router(owner.router)
    app.include_router(public.router)
    return app
