"""Settings, read from environment variables (and .env in development)."""
import os
from dataclasses import dataclass, field, fields
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    public_base_url: str = "http://localhost:8000"
    database_path: str = "hookline.db"
    database_url: str = field(default="", repr=False)  # PostgreSQL. Empty means SQLite
    client_ip_header: str = ""
    signups_open: bool = True
    session_hours: int = 24
    max_body_bytes: int = 16_384
    body_timeout_seconds: float = 10
    # Rate limits: how many at once, and how many more are earned per second.
    ip_burst: int = 10
    ip_per_second: float = 1
    widget_burst: int = 100
    widget_per_second: float = 5
    login_burst: int = 10
    login_per_second: float = 0.1
    geo_provider_a_url: str = "http://ip-api.com/json/{ip}?fields=status,message,country,countryCode,city"
    geo_provider_b_url: str = "https://ipapi.co/{ip}/json/"
    geo_timeout_seconds: float = 1.5
    geo_local_test_ip: str = ""
    email_mode: str = "console"  # console, smtp, or fail
    email_from: str = "hookline@localhost"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = field(default="", repr=False)
    notify_max_attempts: int = 5
    notify_retry_seconds: float = 2

    @classmethod
    def from_env(cls) -> "Settings":
        """Each setting is read from the variable with the same name in capitals."""
        load_dotenv(ROOT / ".env")
        values = {}
        for setting in fields(cls):
            raw = os.getenv(setting.name.upper(), "").strip()
            if not raw:
                continue
            if setting.type is bool:
                values[setting.name] = raw.lower() in ("1", "true", "yes", "on")
            else:
                values[setting.name] = setting.type(raw)
        return cls(**values)
