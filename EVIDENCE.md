# Evidence

One proof for every requirement in Section 6 of the brief. All output below is pasted from real runs
on 2026-12-25.

- Lines starting with `PASS` come from `python -m scripts.probe`, which talks to a live server over HTTP.
  The server was started with `python run.py --mock-geo --fail-email`, so **every notification email was
  failing** during all of these checks.
- Lines starting with `tests/` come from `python -m pytest -v` (136 passed).
- The same tests and probes also pass on a clean Linux machine: [CI run](https://github.com/kunwarfaiq/flyrank-capstone-hookline/actions/runs/51786623104).

## Widget management

### [x] Authenticated CRUD endpoints; requests without valid auth are rejected

```
PASS  Requests without valid auth are rejected
      GET /api/widgets -> 401 {"error":{"code":"unauthorized","message":"Send your token as 'Authorization: Bearer <token>'."}}
PASS  Create, read and update work
      statuses: [201, 200, 200]
PASS  Delete works

tests/test_owner_api.py::test_requests_without_valid_auth_are_rejected PASSED (18 cases)
tests/test_owner_api.py::test_widget_create_read_update_delete PASSED
tests/test_owner_api.py::test_expired_session_is_rejected PASSED
```

### [x] Tenant A cannot read or modify tenant B's widgets or submissions

```
PASS  Another tenant cannot read, change or delete the widget
      GET /api/widgets/wgt_cc1cecd87b7444c0 -> 404 {"error":{"code":"not_found","message":"Widget not found."}}
      PUT /api/widgets/wgt_cc1cecd87b7444c0 -> 404 {"error":{"code":"not_found","message":"Widget not found."}}
      DELETE /api/widgets/wgt_cc1cecd87b7444c0 -> 404 {"error":{"code":"not_found","message":"Widget not found."}}
PASS  Another tenant does not see it

tests/test_owner_api.py::test_tenant_b_cannot_see_or_change_tenant_a_widgets PASSED
tests/test_submissions.py::test_valid_cross_origin_submission_is_stored_for_the_right_widget_and_tenant PASSED
tests/test_stats.py::test_stats_never_include_another_tenant PASSED
tests/test_database.py::test_database_refuses_submission_under_the_wrong_tenant PASSED
```

## Widget delivery

### [x] Embed snippet generated per widget

```
PASS  Embed snippet is generated per widget
      <script src="http://localhost:8000/widget.js?id=wgt_cc1cecd87b7444c0"></script>

tests/test_owner_api.py::test_snippet_is_one_script_tag_for_this_widget PASSED
```

### [x] Public config endpoint: small payload, correct cache headers

```
PASS  Config is small and cached
      356 bytes, Cache-Control: public, max-age=60, ETag: "cd9b1f9e0d66311b"
      asked again with that ETag -> 304

tests/test_delivery.py::test_config_is_small_cached_and_open_to_any_site PASSED
tests/test_delivery.py::test_unchanged_config_is_a_304_and_an_edit_is_not PASSED
```

### [x] Widget JavaScript is a versioned bundle

```
PASS  Script is a versioned bundle
      /widget.js -> Cache-Control: public, max-age=300
      /assets/widget.ea1c7457f1.js -> Cache-Control: public, max-age=31536000, immutable

tests/test_delivery.py::test_new_bundle_content_means_a_new_address PASSED
tests/test_delivery.py::test_old_bundle_address_still_works_but_is_not_kept_for_long PASSED
```

### [x] The widget renders on a page from a different origin

The page is served from port 5500 and the API from port 8000. This is a real Chromium window. The page's
own CSS has a crimson, tilted button style, to show that it does not leak into the widget.

![Signup form on the customer page](docs/images/widget-on-customer-site.png)
![Popover on the customer page](docs/images/popover-on-customer-site.png)

What the browser did, including filling in and sending the form:

```
page origin: http://localhost:5500
signup sent, success message shown
server's field error shown in the form
bot got the same success message
   GET :8000/widget.js?id=wgt_demo_signup 200
   GET :8000/widget.js?id=wgt_demo_popover 200
   GET :8000/assets/widget.ea1c7457f1.js 200
   GET :8000/widgets/wgt_demo_popover/config 200
   GET :8000/widgets/wgt_demo_signup/config 200
   POST :8000/submissions 201
   POST :8000/submissions 422
works from file:// too
```

## Public submission API

### [x] Cross-origin submissions work: CORS headers correct, preflight handled

```
PASS  Preflight is answered
      OPTIONS /submissions -> 204 {"access-control-allow-origin": "*", "access-control-allow-methods": "POST, OPTIONS", "access-control-allow-headers": "Content-Type, Idempotency-Key", "access-control-max-age": "600"}
PASS  PROBE 1: valid cross-origin submission is stored and on the dashboard
      POST /submissions -> 201 {"id":"sub_6c476d7cc3ae0fc1","status":"received"}
      dashboard shows {'email': 'ada@example.com'} from http://localhost:5500

tests/test_submissions.py::test_preflight_is_answered PASSED
tests/test_submissions.py::test_owner_api_gives_other_websites_no_cors_access PASSED
```

### [x] All input validated; malformed and oversized payloads get 4xx JSON errors

```
PASS  PROBE 2: malformed and oversized payloads get clean 4xx JSON
      POST /submissions -> 400 {"error":{"code":"invalid_json","message":"The request body is not valid JSON."}}
      POST /submissions -> 400 {"error":{"code":"invalid_json","message":"The request body is not valid JSON."}}
      POST /submissions -> 422 {"error":{"code":"validation_failed","message":"Please check the form.","fields":{"email":"Enter a valid email address."}}}
      POST /submissions -> 422 {"error":{"code":"validation_failed","message":"Please check the form.","fields":{"is_admin":"This form has no such field."}}}
      POST /submissions -> 413 {"error":{"code":"too_large","message":"The request body may be at most 16384 bytes."}}

tests/test_submissions.py::test_malformed_payload_is_a_clean_4xx_never_a_500 PASSED (16 cases)
tests/test_submissions.py::test_invalid_answers_get_a_message_per_field PASSED (5 cases)
tests/test_submissions.py::test_oversized_payload_is_413_with_or_without_a_declared_length PASSED
tests/test_submissions.py::test_other_content_types_are_415 PASSED
```

### [x] Valid submissions stored safely, linked to the right widget and tenant

From a fresh clone, using the README's curl command and the real geo providers:

```
POST /submissions -> {"id":"sub_b630474f56a7c748","status":"received"}
GET /api/submissions?limit=1 ->
{"id":"sub_b630474f56a7c748","widget_id":"wgt_demo_signup","data":{"email":"ada@example.com"},
 "country":"United States","country_code":"US","city":"Ashburn","geo_provider":"ip-api.com",
 "origin":"http://localhost:5500","created_at":"2026-12-25T12:42:55.302177Z"}
```

```
PASS  A retry with the same key is stored once
      POST /submissions -> 201 {"id":"sub_27b7a3f759e72e7a","status":"received"}
      POST /submissions -> 200 {"id":"sub_27b7a3f759e72e7a","status":"received"}

tests/test_submissions.py::test_valid_cross_origin_submission_is_stored_for_the_right_widget_and_tenant PASSED
tests/test_submissions.py::test_simultaneous_retries_are_stored_once PASSED
tests/test_database.py::test_failed_transaction_saves_nothing PASSED
```

## Abuse protection

### [x] Rate limiting returns 429 under a burst, and legitimate traffic is still served

```
PASS  PROBE 3: a burst gets 429s and normal traffic still works
      30 rapid requests: 4 x 201, 26 x 429
      POST /submissions -> 429 {"error":{"code":"rate_limited","message":"Too many requests. Please wait a moment and try again."}}  Retry-After: 1
      next normal request, after waiting that long -> 201

tests/test_abuse.py::test_burst_from_one_ip_gets_429_while_others_are_still_served PASSED
tests/test_abuse.py::test_widget_limit_covers_many_ips_but_rejected_requests_do_not_use_it_up PASSED
tests/test_abuse.py::test_forged_forwarded_header_does_not_dodge_the_limit PASSED
```

### [x] A spam-prevention technique blocks a spam submission

```
PASS  PROBE 6: a filled honeypot is silently dropped
      the bot sees 201 {"id":"sub_70ca36bb6e1bab65","status":"received"}
      submissions before and after: 7, 7. Spam blocked: 1

tests/test_abuse.py::test_filled_honeypot_looks_like_success_but_stores_nothing PASSED
```

## Enrichment and safe side effects

### [x] Provider A down, provider B answers, submission enriched

```
PASS  PROBE 4: provider A answers
      POST /submissions -> 201 {"id":"sub_66496fe61c7de55a","status":"received"}
      stored with city=Mock City A country=Pakistan geo_provider=ip-api.com
PASS  PROBE 4: A is down, B answers
      POST /submissions -> 201 {"id":"sub_a65d94a62eceedf0","status":"received"}
      stored with city=Mock City B country=Germany geo_provider=ipapi.co

tests/test_geo.py::test_provider_a_broken_in_any_way_means_b_answers PASSED (7 cases)
tests/test_geo.py::test_hanging_provider_is_cut_off PASSED
```

### [x] All providers down, submission still succeeds

```
PASS  PROBE 4: both are down, stored anyway without geo
      POST /submissions -> 201 {"id":"sub_74ba88bb88d93203","status":"received"}
      stored with city=None country=None geo_provider=None

tests/test_geo.py::test_both_providers_down_still_stores_the_submission PASSED
```

### [x] A failing confirmation email does not prevent the submission from being stored

```
PASS  PROBE 5: the email side effect throws, submissions are stored anyway
      10 submissions stored, 6 notification(s) given up so far

server log:
ERROR hookline.notifications: ALERT: notification for sub_e9df22c979f1959a given up after 5 attempts. The submission itself is safe. (ConnectionError: EMAIL_MODE=fail: this mailer always breaks)

tests/test_notifications.py::test_broken_email_never_affects_the_submission_and_ends_in_an_alert PASSED
tests/test_notifications.py::test_email_that_recovers_is_delivered_on_a_retry PASSED
```

## Documentation

### [x] README with architecture diagram, setup and API docs; required files present

[README.md](README.md), [capstone.yaml](capstone.yaml), [BUILDLOG.md](BUILDLOG.md),
[.env.example](.env.example), [docs/DESIGN.md](docs/DESIGN.md). The CI job `probes` follows the README's
steps on a clean machine: [CI run](https://github.com/kunwarfaiq/flyrank-capstone-hookline/actions/runs/51786623104).

## Shared requirements for every capstone

| # | Requirement | Where |
|---|---|---|
| 1 | Layered architecture | `app/api` (HTTP), `app/services` (rules), `app/data` (SQL) |
| 2 | Validation at the boundary | `test_malformed_payload_is_a_clean_4xx_never_a_500` and the checks above |
| 3 | Background job with retries and an alert | `app/services/notifications.py`, log line above, `test_worker_runs_with_the_app_and_picks_up_interrupted_jobs` |
| 4 | Migrations, indexes, isolated tenants | `app/data/migrations/`, `test_migrations_run_once`, `test_database_refuses_submission_under_the_wrong_tenant` |
| 5 | Idempotency | `test_retry_with_the_same_key_is_stored_once`, `test_simultaneous_retries_are_stored_once` |
| 6 | Secrets clean | `.env` is git-ignored, passwords and tokens are stored only as hashes, `test_visitor_ip_is_never_logged` |
| 7 | AI cost tracked | Not applicable: the product makes no AI calls |
