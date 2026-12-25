"""Fill the database with demo data.

    python -m scripts.seed                 replaces the two demo accounts, touches nothing else
    python -m scripts.seed --if-missing    leaves demo accounts that already exist as they are
"""
import argparse
import hashlib
import json
import os
import random
import sys

from app.config import Settings
from app.data import submissions, tenants, widgets
from app.data.db import open_database, timestamp
from app.services.accounts import hash_password

PUBLIC_PASSWORD = "change-me-demo-password"
EMAIL = {"name": "email", "label": "Email", "type": "email", "required": True, "max_length": 254}
NAME = {"name": "name", "label": "Your name", "type": "text", "required": False, "max_length": 100}
MESSAGE = {"name": "message", "label": "Message", "type": "textarea", "required": True, "max_length": 2000}


def widget(kind, title, description, fields, button, color, launcher="Contact us"):
    display = {
        "color": color,
        "position": "bottom-right",
        "launcher_text": launcher,
        "success_message": "Thank you! We will be in touch.",
    }
    return {"type": kind, "title": title, "description": description, "fields": fields, "button_text": button, "display": display}


ACCOUNTS = {
    ("Rosewood Bakery", "bakery@example.com"): {
        "wgt_demo_signup": widget("signup_form", "The Friday bake list", "One email a week with what comes out of the oven.", [EMAIL, NAME], "Sign me up", "#8a3b12"),
        "wgt_demo_popover": widget("popover", "Order a cake", "Tell us the date and how many people.", [EMAIL, MESSAGE], "Send request", "#1f5c4a", "Order a cake"),
    },
    ("Northside Cycles", "cycles@example.com"): {
        "wgt_demo_contact": widget("contact_form", "Book a repair", "", [NAME, EMAIL, MESSAGE], "Book", "#2f5bea"),
    },
}
PLACES = [("Pakistan", "PK", "Lahore"), ("Pakistan", "PK", "Karachi"), ("Germany", "DE", "Berlin"), ("United Kingdom", "GB", "Leeds"), (None, None, None)]


def add_submissions(conn, owner_id: str, widget_id: str, fields: list[dict], pick: random.Random) -> int:
    count = pick.randint(12, 24)
    for n in range(count):
        data = {"email": f"visitor{n}@example.com", "name": f"Visitor {n}", "message": "Is Saturday possible?"}
        data = {field["name"]: data[field["name"]] for field in fields}
        country, code, city = pick.choice(PLACES)
        location = {"country": country, "country_code": code, "city": city, "geo_provider": "demo" if country else None}
        digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        row = submissions.insert(conn, {"id": widget_id, "tenant_id": owner_id}, data, digest, location, "http://localhost:5500")
        moment = timestamp(-pick.randint(60, 14 * 86_400))
        conn.execute("UPDATE submissions SET created_at = ? WHERE id = ?", (moment, row["id"]))
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the database with demo data.")
    parser.add_argument("--if-missing", action="store_true", help="keep demo accounts that already exist")
    options = parser.parse_args()

    settings = Settings.from_env()
    password = os.getenv("DEMO_PASSWORD") or PUBLIC_PASSWORD
    if settings.database_url and password == PUBLIC_PASSWORD:
        sys.exit("Set DEMO_PASSWORD to a password of your own first. The default one is public on GitHub.")
    db = open_database(settings)
    db.migrate()
    pick = random.Random(7)  # the same demo data every time
    with db.write() as conn:
        for (name, email), demo_widgets in ACCOUNTS.items():
            if options.if_missing and tenants.by_email(conn, email):
                print(f"{name}: already there, not changed")
                continue
            conn.execute("DELETE FROM tenants WHERE email = ?", (email,))
            owner = tenants.insert(conn, name, email, hash_password(password))
            print(f"{name}: log in as {email}")
            for widget_id, values in demo_widgets.items():
                widgets.insert(conn, owner["id"], values, widget_id)
                print(f"  {widget_id}: {add_submissions(conn, owner['id'], widget_id, values['fields'], pick)} submissions")
    db.close()
    print(f"Password for both: DEMO_PASSWORD from .env, or '{PUBLIC_PASSWORD}' if not set")


if __name__ == "__main__":
    main()
