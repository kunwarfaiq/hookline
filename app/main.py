"""Builds the app: settings, services, middleware, routes."""
import logging

from fastapi import FastAPI

from .api import errors, owner
from .config import Settings
from .data.db import Database
from .services.accounts import Accounts
from .services.widgets import Widgets


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = Database(settings.database_path)
    db.migrate()

    app = FastAPI(title="Hookline", description="Embeddable widgets and lead capture.")
    app.state.settings = settings
    app.state.db = db
    app.state.accounts = Accounts(db, settings.session_hours)
    app.state.widgets = Widgets(db, settings.public_base_url)

    errors.install(app)
    app.add_middleware(errors.UnhandledErrors)

    @app.get("/health", tags=["service"])
    def health():
        return {"status": "ok"}

    app.include_router(owner.router)
    return app
