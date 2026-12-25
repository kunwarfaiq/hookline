"""Check a running Hookline against every requirement, over real HTTP.

    python -m scripts.seed
    python run.py --mock-geo --fail-email      (in one terminal)
    python -m scripts.probe                    (in another, takes under a minute)

--fail-email breaks every notification on purpose, so all submissions below succeed while the
email side effect is failing. The script removes the widget it creates when it is done.
"""
import json
import os
import re
import sys
import time

import httpx

from app.config import Settings
from scripts import customer_site, mock_geo

SITE = f"http://localhost:{customer_site.PORT}"
GEO = f"http://127.0.0.1:{mock_geo.PORT}"
local = httpx.Client(timeout=15)  # for the mock geo switches and the customer page
failures = []


def check(title: str, passed: bool, *details) -> None:
    print(f"{'PASS' if passed else 'FAIL'}  {title}")
    for detail in details:
        print(f"      {detail}")
    if not passed:
        failures.append(title)


def brief(response: httpx.Response) -> str:
    text = response.text if len(response.text) < 170 else response.text[:167] + "..."
    return f"{response.request.method} {response.request.url.raw_path.decode()} -> {response.status_code} {text}"


def main() -> int:
    settings = Settings.from_env()
    password = os.getenv("DEMO_PASSWORD") or "change-me-demo-password"
    api = httpx.Client(base_url=f"http://127.0.0.1:{settings.port}", timeout=15)

    def login(email: str) -> dict:
        response = api.post("/api/auth/login", json={"email": email, "password": password})
        if response.status_code != 200:
            sys.exit(f"Cannot log in as {email}. Run 'python -m scripts.seed' first.\n{brief(response)}")
        return {"Authorization": f"Bearer {response.json()['token']}"}

    owner, stranger = login("bakery@example.com"), login("cycles@example.com")
    body = {
        "type": "signup_form",
        "title": "Probe",
        "fields": [{"name": "email", "label": "Email", "type": "email", "required": True}],
    }

    print("\n--- Widget management ---")
    no_token = api.get("/api/widgets")
    check("Requests without valid auth are rejected", no_token.status_code == 401, brief(no_token))
    created = api.post("/api/widgets", json=body, headers=owner)
    widget_id = created.json()["id"]
    path = f"/api/widgets/{widget_id}"
    try:
        read = api.get(path, headers=owner)
        updated = api.put(path, json={**body, "title": "Probe 2"}, headers=owner)
        crud = [created.status_code, read.status_code, updated.status_code]
        check("Create, read and update work", crud == [201, 200, 200], f"statuses: {crud}")
        blocked = [api.get(path, headers=stranger), api.put(path, json=body, headers=stranger), api.delete(path, headers=stranger)]
        check("Another tenant cannot read, change or delete the widget", all(r.status_code == 404 for r in blocked), *map(brief, blocked))
        snippet = api.get(f"{path}/snippet", headers=owner)
        check("Embed snippet is generated per widget", widget_id in snippet.json()["snippet"], snippet.json()["snippet"])
        run_public_checks(api, owner, stranger, widget_id)
    finally:
        for provider in "ab":
            local.post(f"{GEO}/{provider}/up")
        deleted = api.delete(path, headers=owner)
        print("\n--- Clean up ---")
        check("Delete works", (deleted.status_code, api.get(path, headers=owner).status_code) == (204, 404))

    print(f"\n{len(failures)} failed" if failures else "\nAll checks passed")
    return 1 if failures else 0


def run_public_checks(api: httpx.Client, owner: dict, stranger: dict, widget_id: str) -> None:
    def send(fields: dict, **headers) -> httpx.Response:
        return api.post("/submissions", json={"widget_id": widget_id, "fields": fields}, headers={"Origin": SITE, **headers})

    def patient_send(fields: dict, **headers) -> httpx.Response:
        """Like a polite client: if we are being limited, wait as long as we are told."""
        while (response := send(fields, **headers)).status_code == 429:
            time.sleep(int(response.headers["retry-after"]))
        return response

    def leads(headers: dict = owner) -> list[dict]:
        return api.get("/api/submissions", params={"widget_id": widget_id}, headers=headers).json()["submissions"]

    def place(row: dict) -> str:
        return f"stored with city={row['city']} country={row['country']} geo_provider={row['geo_provider']}"

    print("\n--- Widget delivery ---")
    config = api.get(f"/widgets/{widget_id}/config", headers={"Origin": SITE})
    again = api.get(f"/widgets/{widget_id}/config", headers={"If-None-Match": config.headers["etag"]})
    check(
        "Config is small and cached",
        "max-age=60" in config.headers["cache-control"] and len(config.content) < 1024 and again.status_code == 304,
        f"{len(config.content)} bytes, Cache-Control: {config.headers['cache-control']}, ETag: {config.headers['etag']}",
        f"asked again with that ETag -> {again.status_code}",
    )
    loader = api.get("/widget.js", params={"id": widget_id})
    bundle_path = re.search(r"/assets/widget\.\w+\.js", loader.text)[0]
    bundle = api.get(bundle_path)
    check(
        "Script is a versioned bundle",
        "immutable" in bundle.headers["cache-control"] and "max-age=300" in loader.headers["cache-control"],
        f"/widget.js -> Cache-Control: {loader.headers['cache-control']}",
        f"{bundle_path} -> Cache-Control: {bundle.headers['cache-control']}",
    )
    page = local.get(SITE)
    check("Customer page is on another origin and holds the snippet", "/widget.js?id=" in page.text, f"page: {SITE}  API: {api.base_url}")

    print("\n--- Public submission API ---")
    preflight = api.options(
        "/submissions",
        headers={"Origin": SITE, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"},
    )
    allow = {k: v for k, v in preflight.headers.items() if k.startswith("access-control")}
    check("Preflight is answered", preflight.status_code == 204 and allow["access-control-allow-origin"] == "*", f"OPTIONS /submissions -> 204 {json.dumps(allow)}")

    first = send({"email": "ada@example.com"})
    rows = leads()
    check("PROBE 1: valid cross-origin submission is stored and on the dashboard", first.status_code == 201 and rows[0]["id"] == first.json()["id"], brief(first), f"dashboard shows {rows[0]['data']} from {rows[0]['origin']}")
    check("Another tenant does not see it", leads(stranger) == [])

    json_type = {"Content-Type": "application/json", "Origin": SITE}
    bad = [
        api.post("/submissions", content=b"{oops", headers=json_type),
        api.post("/submissions", content=b"[" * 9000, headers=json_type),
        send({"email": "not-an-email"}),
        send({"email": "a@b.co", "is_admin": "yes"}),
        send({"email": "x" * 50_000}),
    ]
    check("PROBE 2: malformed and oversized payloads get clean 4xx JSON", [r.status_code for r in bad] == [400, 400, 422, 422, 413] and all("error" in r.json() for r in bad), *map(brief, bad))

    key = {"Idempotency-Key": f"probe-{time.time_ns()}"}
    pair = [patient_send({"email": "retry@example.com"}, **key), patient_send({"email": "retry@example.com"}, **key)]
    check("A retry with the same key is stored once", [r.status_code for r in pair] == [201, 200] and pair[0].json() == pair[1].json(), *map(brief, pair))

    print("\n--- Abuse protection ---")
    burst = [send({"email": "flood@example.com"}) for _ in range(30)]
    codes = [r.status_code for r in burst]
    limited = next((r for r in burst if r.status_code == 429), None)
    after = patient_send({"email": "calm@example.com"})
    check(
        "PROBE 3: a burst gets 429s and normal traffic still works",
        limited is not None and after.status_code == 201,
        f"30 rapid requests: {codes.count(201)} x 201, {codes.count(429)} x 429",
        brief(limited) + f"  Retry-After: {limited.headers['retry-after']}" if limited else "no 429 seen",
        f"next normal request, after waiting that long -> {after.status_code}",
    )
    before = len(leads())
    bot = patient_send({"email": "bot@example.com", "fax_number": "555-0100"})
    spam = api.get("/api/stats", params={"widget_id": widget_id}, headers=owner).json()["per_widget"][0]["spam_blocked"]
    check("PROBE 6: a filled honeypot is silently dropped", bot.status_code == 201 and len(leads()) == before and spam == 1, f"the bot sees {bot.status_code} {bot.text}", f"submissions before and after: {before}, {len(leads())}. Spam blocked: {spam}")

    print("\n--- Enrichment and side effects ---")
    for title, down, provider in (
        ("PROBE 4: provider A answers", "", "ip-api.com"),
        ("PROBE 4: A is down, B answers", "a", "ipapi.co"),
        ("PROBE 4: both are down, stored anyway without geo", "ab", None),
    ):
        for name in "ab":
            local.post(f"{GEO}/{name}/{'down' if name in down else 'up'}")
        response = patient_send({"email": "geo@example.com"})
        row = leads()[0]
        check(title, response.status_code == 201 and row["id"] == response.json()["id"] and row["geo_provider"] == provider, brief(response), place(row))

    # Every submission above was accepted while emails were failing. Wait for a job to run out of retries.
    deadline = time.monotonic() + 45
    while not (failed := api.get("/api/stats", params={"widget_id": widget_id}, headers=owner).json()["failed_notifications"]):
        if time.monotonic() > deadline:
            break
        time.sleep(0.5)
    check("PROBE 5: the email side effect throws, submissions are stored anyway", failed > 0, f"{len(leads())} submissions stored, {failed} notification(s) given up so far" if failed else "no failed email seen: is the server running with --fail-email?")


if __name__ == "__main__":
    sys.exit(main())
