"""Rules for managing widgets. A widget of another tenant is simply "not found"."""
from ..data import widgets
from ..data.db import Database
from ..errors import NotFound
from .spam import HONEYPOT_FIELD

PUBLIC_KEYS = ("id", "type", "title", "description", "fields", "button_text", "display")


class Widgets:
    def __init__(self, db: Database, public_base_url: str):
        self.db = db
        self.base_url = public_base_url.rstrip("/")

    def snippet(self, widget_id: str) -> str:
        return f'<script src="{self.base_url}/widget.js?id={widget_id}"></script>'

    def create(self, tenant_id: str, values: dict) -> dict:
        with self.db.write() as conn:
            return self._for_owner(widgets.insert(conn, tenant_id, values))

    def list(self, tenant_id: str) -> list[dict]:
        with self.db.read() as conn:
            return [self._for_owner(widget) for widget in widgets.list_for(conn, tenant_id)]

    def get(self, tenant_id: str, widget_id: str) -> dict:
        with self.db.read() as conn:
            widget = widgets.get(conn, tenant_id, widget_id)
        if widget is None:
            raise NotFound("Widget not found.")
        return self._for_owner(widget)

    def update(self, tenant_id: str, widget_id: str, values: dict) -> dict:
        with self.db.write() as conn:
            if not widgets.update(conn, tenant_id, widget_id, values):
                raise NotFound("Widget not found.")
        return self.get(tenant_id, widget_id)

    def delete(self, tenant_id: str, widget_id: str) -> None:
        with self.db.write() as conn:
            if not widgets.delete(conn, tenant_id, widget_id):
                raise NotFound("Widget not found.")

    def public_config(self, widget_id: str) -> dict:
        """Only what the script needs to draw the form. Nothing about the owner."""
        with self.db.read() as conn:
            widget = widgets.public(conn, widget_id)
        if widget is None:
            raise NotFound("Widget not found.")
        return {**{key: widget[key] for key in PUBLIC_KEYS}, "honeypot": HONEYPOT_FIELD}

    def _for_owner(self, widget: dict) -> dict:
        shown = {key: value for key, value in widget.items() if key != "tenant_id"}
        return {**shown, "snippet": self.snippet(widget["id"])}
