# Hookline: design

## Problem

A customer wants a signup or contact form on a website we do not control. We give them one
`<script>` tag. Everything the visitor sends comes straight from the public internet, so the
backend has to assume the input is wrong, the traffic is hostile, and every outside service it
depends on will fail at some point.

## The embed flow

```
snippet   <script src="https://HOST/widget.js?id=wgt_...">     pasted once, never changes
   |
loader    GET /widget.js?id=...            tiny, cached 5 minutes
   |        points at the current bundle, so a release reaches every site by itself
   |
   +--->  GET /assets/widget.<hash>.js     the real code, cached 1 year, immutable
   +--->  GET /widgets/<id>/config         title, fields, colours, cached 60 seconds + ETag
   |
render    form drawn inside a Shadow DOM, so the site's CSS and ours cannot break each other
   |
submit    POST /submissions                cross-origin JSON, so the browser preflights it
```

## Three request paths, kept apart

| Path | Who | Auth | CORS | Cached |
|---|---|---|---|---|
| `/api/*` | widget owner | bearer token | none, on purpose | no |
| `/widget.js`, `/assets/*`, `/widgets/{id}/config` | any website | public | `*` | yes |
| `/submissions` | any visitor | public | `*`, preflight answered | no |

The public endpoints use no cookies, so `Access-Control-Allow-Origin: *` gives an attacker
nothing they could not do with curl. The owner API sends no CORS headers at all, so no other
website's JavaScript can read from it.

## Data model

| Table | Main columns | Indexes and rules |
|---|---|---|
| `tenants` | id, name, email, password_hash | email unique |
| `sessions` | token_hash, tenant_id, expires_at | only the hash of a token is stored |
| `widgets` | id, tenant_id, type, title, description, fields (JSON), button_text, display (JSON) | (tenant_id, created_at) |
| `submissions` | id, tenant_id, widget_id, data (JSON), country, country_code, city, geo_provider, origin, idempotency_key | (tenant_id, created_at), (widget_id, created_at), unique (widget_id, idempotency_key) |
| `spam_blocked` | widget_id, day, count | one counter row per widget per day |
| `jobs` | submission_id, status, attempts, run_at, last_error | (status, run_at), one job per submission |

**Tenancy.** Every owner query filters on `tenant_id`. On top of that, `submissions` has a
two-column foreign key `(widget_id, tenant_id)`, so the database itself refuses a submission
filed under the wrong tenant. Another tenant's widget returns 404, not 403, so ids cannot be
probed.

**Two databases.** The same SQL runs on SQLite, the default, and on PostgreSQL, for hosts that wipe
local files. Rules that must hold when two requests arrive together, such as one account per email and
one row per `Idempotency-Key`, are unique constraints in the database, not checks in the code.

**Visitor IP.** It is used for rate limiting and the geo lookup, and never stored.

## What happens to one submission

```
POST /submissions
  body over 16 KB?            413
  too many from this IP?      429 + Retry-After
  not JSON / wrong shape?     415 / 400 / 422
  unknown widget?             404
  honeypot filled?            fake 201, nothing stored, spam counter +1
  a field is invalid?         422 with one message per field
  too many for this widget?   429 + Retry-After
  geo: provider A, else B, else no geo
  same Idempotency-Key?       200 with the original submission, or 409 if the answers differ
  store submission + notification job in one transaction
201
```

The IP limit runs before the widget limit. If it were the other way round, one attacker's
rejected requests would use up the widget's allowance and lock out real visitors.

The notification runs later in a background worker: five attempts with growing delays, then the
job is marked dead and an alert is logged. The visitor's response never waits for it. Between jobs the
worker sleeps until a new submission or the next retry, so an idle site leaves its database alone.

It is sent to the widget **owner**, not to the address typed into the form. Mailing whatever
address a stranger types would let anyone use the form to flood someone else's inbox.

## API contracts

**Owner** (JSON, `Authorization: Bearer <token>`)

- `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`
- `POST /api/widgets`, `GET /api/widgets`, `GET|PUT|DELETE /api/widgets/{id}`
- `GET /api/widgets/{id}/snippet`
- `GET /api/submissions?widget_id=&limit=&offset=`, `GET /api/submissions/{id}`
- `GET /api/stats?days=30&widget_id=`

**Customer website**

- `GET /widget.js?id=`, `GET /assets/widget.<hash>.js`, `GET /widgets/{id}/config`

**Visitor**

- `POST /submissions` with
  `{"widget_id": "wgt_...", "fields": {"email": "a@b.co"}}` and an optional `Idempotency-Key`

Every error has the same shape:
`{"error": {"code": "validation_failed", "message": "...", "fields": {"email": "..."}}}`

## Layers

`app/api` (HTTP only) calls `app/services` (rules) which calls `app/data` (SQL only).
Services raise plain errors such as `NotFound`; only the HTTP layer knows about status codes.

## Non-goal

**No form builder.** Three widget types and five field types, set through the API. No drag and
drop, no themes, no conditional fields. The grade and the hard problems are in the public
backend.
