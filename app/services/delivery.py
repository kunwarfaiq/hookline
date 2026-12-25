"""The JavaScript we serve. The bundle's address contains a hash of its content, so a new version
is a new address: browsers can keep each one forever and still never run old code."""
import hashlib
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"


class WidgetScripts:
    def __init__(self):
        self.bundle = (STATIC / "widget.js").read_bytes()
        self.bundle_name = f"widget.{hashlib.sha256(self.bundle).hexdigest()[:10]}.js"
        loader = (STATIC / "loader.js").read_text(encoding="utf-8")
        self.loader = loader.replace("__BUNDLE_PATH__", f"/assets/{self.bundle_name}").encode()
