import pytest
from fastapi.testclient import TestClient

from app.errors import RateLimited
from app.services.rate_limit import RateLimiter, ip_key
from tests.conftest import PASSWORD, new_owner, new_widget
from tests.test_submissions import stored, submit


def visitor(app, ip):
    return TestClient(app, client=(ip, 50000))


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_bucket_allows_a_burst_then_refills_with_time():
    clock = Clock()
    limiter = RateLimiter(burst=3, per_second=0.5, clock=clock)
    for _ in range(3):
        limiter.check("a")
    with pytest.raises(RateLimited) as blocked:
        limiter.check("a")
    assert blocked.value.retry_after == 2
    limiter.check("b")  # other visitors are not affected
    clock.now = 2
    limiter.check("a")


def test_limiter_memory_is_bounded():
    limiter = RateLimiter(burst=1, per_second=1, max_keys=100)
    for n in range(1000):
        limiter.check(f"ip-{n}")
    assert len(limiter._buckets) == 100


def test_ipv6_visitors_are_limited_per_network():
    assert ip_key("2001:db8:1:2:aaaa::1") == ip_key("2001:db8:1:2:bbbb::9")
    assert ip_key("2001:db8:1:2::1") != ip_key("2001:db8:1:3::1")
    assert ip_key("::ffff:203.0.113.5") == ip_key("203.0.113.5") == "203.0.113.5"


def test_burst_from_one_ip_gets_429_while_others_are_still_served(make_app):
    # The refill is close to zero, so the numbers are exact no matter how fast the test runs.
    app = make_app(ip_burst=5, ip_per_second=0.001)
    owner = new_owner(TestClient(app))
    widget = new_widget(TestClient(app), owner)

    attacker = visitor(app, "203.0.113.5")
    replies = [submit(attacker, widget) for _ in range(20)]
    assert [r.status_code for r in replies] == [201] * 5 + [429] * 15
    assert int(replies[-1].headers["retry-after"]) >= 1
    assert replies[-1].headers["access-control-allow-origin"] == "*"
    assert replies[-1].json()["error"]["code"] == "rate_limited"

    assert submit(visitor(app, "198.51.100.7"), widget).status_code == 201
    assert len(stored(TestClient(app), owner)) == 6


def test_junk_counts_against_the_ip_limit_too(make_app):
    client = TestClient(make_app(ip_burst=3, ip_per_second=0.001))
    codes = [client.post("/submissions", content=b"junk").status_code for _ in range(5)]
    assert codes == [415, 415, 415, 429, 429]


def test_widget_limit_covers_many_ips_but_rejected_requests_do_not_use_it_up(make_app):
    app = make_app(widget_burst=3, widget_per_second=0.001)
    owner = new_owner(TestClient(app))
    widget, other = new_widget(TestClient(app), owner), new_widget(TestClient(app), owner)

    for n in range(5):
        assert submit(visitor(app, f"203.0.113.{n}"), widget, {"email": "bad"}).status_code == 422
    codes = [submit(visitor(app, f"198.51.100.{n}"), widget).status_code for n in range(5)]
    assert codes == [201, 201, 201, 429, 429]
    assert submit(visitor(app, "198.51.100.9"), other).status_code == 201


def test_forged_forwarded_header_does_not_dodge_the_limit(make_app):
    client = TestClient(make_app(ip_burst=2, ip_per_second=0.001))
    codes = [
        client.post("/submissions", content=b"x", headers={"X-Forwarded-For": f"9.9.9.{n}"}).status_code
        for n in range(4)
    ]
    assert codes == [415, 415, 429, 429]


def test_behind_our_proxy_the_last_forwarded_address_counts(make_app):
    client = TestClient(make_app(ip_burst=1, ip_per_second=0.001, trust_proxy_headers=True))

    def send(forwarded):
        return client.post("/submissions", content=b"x", headers={"X-Forwarded-For": forwarded}).status_code

    assert send("203.0.113.5") == 415
    assert send("1.1.1.1, 203.0.113.5") == 429  # the client made up the first part
    assert send("203.0.113.6") == 415


def test_filled_honeypot_looks_like_success_but_stores_nothing(client):
    owner = new_owner(client)
    widget = new_widget(client, owner)
    real = submit(client, widget, {"email": "ada@example.com", "fax_number": ""})
    bot = submit(client, widget, {"email": "bot@example.com", "fax_number": "555-1234"})

    assert bot.status_code == real.status_code == 201
    assert bot.json().keys() == real.json().keys()
    assert [row["data"] for row in stored(client, owner)] == [{"email": "ada@example.com"}]
    with client.app.state.db.read() as conn:
        assert conn.execute("SELECT widget_id, count FROM spam_blocked").fetchone()[:] == (widget["id"], 1)


def test_password_guessing_is_limited(make_app):
    client = TestClient(make_app(login_burst=3, login_per_second=0.001))
    new_owner(client)
    body = {"email": "owner@example.com", "password": PASSWORD + "x"}
    assert [client.post("/api/auth/login", json=body).status_code for _ in range(4)] == [401, 401, 429, 429]
