# Hookline

One line of script puts a lead-capture form on any website. Behind it is a backend built to
receive whatever the public internet sends: it validates, rate limits, filters spam, adds a
location, stores the lead, notifies the owner and shows it all on a dashboard.

```html
<script src="http://localhost:8000/widget.js?id=wgt_demo_signup"></script>
```

![Two Hookline widgets on a page served from another origin](docs/images/popover-on-customer-site.png)

FlyRank Internship, Backend Track capstone. Python and FastAPI, with SQLite or PostgreSQL. No keys or
accounts needed.

## Run it

Needs Python 3.11 or newer.

```
python -m venv .venv
.venv\Scripts\activate            (Windows)    source .venv/bin/activate   (macOS, Linux)
pip install -r requirements.txt

python -m scripts.seed            demo accounts, widgets and submissions
python run.py --mock-geo          starts everything
```

| Open | What it is |
|---|---|
| http://localhost:5500 | A pretend customer's website, on another origin, with two widgets |
| http://localhost:8000/dashboard | Log in as `bakery@example.com`, password `change-me-demo-password` |
| http://localhost:8000/docs | Every endpoint, with a form to try it |

`python run.py` without `--mock-geo` uses the two real geo services. For that, copy
`.env.example` to `.env` first: on localhost every visitor is 127.0.0.1, which has no location,
and the example file sets a stand-in address to look up. All settings are explained in that file.

## Check it

```
python -m pytest                                  136 tests, no network needed

python run.py --mock-geo --fail-email             in one terminal
python -m scripts.probe                           in another: all six acceptance probes, live
```

[EVIDENCE.md](EVIDENCE.md) has the output for every requirement. CI runs both on clean machines for
every push, once with SQLite and once with PostgreSQL.

## Put it online

It runs for free on Render and Neon, set up by [render.yaml](render.yaml). The steps are in
[docs/DEPLOY.md](docs/DEPLOY.md).

## How it works

```
 OWNER                       CUSTOMER'S WEBSITE                 VISITOR
 bearer token                any origin, public, cached         any origin, public, never trusted
   |                           |                                  |
   |  /api/widgets             |  GET /widget.js?id=...           |  POST /submissions
   |  /api/submissions         |    tiny loader, 5 minutes        |
   |  /api/stats               |  GET /assets/widget.<hash>.js    |  size limit ........... 413, 408
   |                           |    the code, 1 year              |  limit per IP ......... 429
   |                           |  GET /widgets/<id>/config        |  JSON and shape ....... 400, 415, 422
   |                           |    the form, 60 seconds          |  honeypot ............. fake 201
   |                           |                                  |  fields of this form .. 422
   |                           |                                  |  limit per widget ..... 429
   |                           |                                  |  geo: A, else B, else none
   v                           v                                  v
 +--------------------------------------------------------------------------------+
 |  app/api       HTTP only: routes, CORS, status codes                           |
 |  app/services  the rules: accounts, validation, limits, spam, geo, emails      |
 |  app/data      SQL only, always limited to one tenant                          |
 +--------------------------------------------------------------------------------+
                                       |
                     submission + email job, saved in one transaction
                                       |
                     background worker: 5 attempts, growing waits, then an alert
```

The reasons behind these choices are in [docs/DESIGN.md](docs/DESIGN.md). The ones worth knowing:

- **The snippet never changes, the code can.** The loader is cached for minutes and names the
  current bundle. The bundle's address contains a hash of its content, so it can be cached forever.
- **The IP limit runs before the widget limit.** Otherwise one attacker's rejected requests would
  use up a widget's allowance and lock out its real visitors.
- **Emails go to the owner, never to the address typed in the form.** Otherwise anyone could use
  the form to flood somebody else's inbox.
- **Headers that claim to hold the visitor's IP are ignored** unless `CLIENT_IP_HEADER` names one.
  Any client can send them and look like a new visitor each time.
- **The email worker sleeps until there is work.** Asking the database every second would keep a free
  database awake around the clock.

## API

Errors always look like this, with `fields` only when specific fields are wrong:

```json
{"error": {"code": "validation_failed", "message": "Please check the form.", "fields": {"email": "Enter a valid email address."}}}
```

### Owner

Send `Authorization: Bearer <token>`. Another tenant's data is always a 404.

| Endpoint | What it does |
|---|---|
| `POST /api/auth/signup` | `{"name", "email", "password"}`, password of 10 characters or more. Returns a token |
| `POST /api/auth/login` | `{"email", "password"}`. Returns a token, valid for 24 hours |
| `POST /api/auth/logout` | Ends this session |
| `POST /api/widgets` | Create a widget, see below. Returns it with its `snippet` |
| `GET /api/widgets` | All your widgets |
| `GET`, `PUT`, `DELETE /api/widgets/{id}` | Read, replace, delete. Deleting also deletes its submissions |
| `GET /api/widgets/{id}/snippet` | The line to paste into a website |
| `GET /api/submissions` | Newest first. Optional `widget_id`, `limit` (up to 100), `offset` |
| `GET /api/submissions/{id}` | One submission |
| `GET /api/stats` | Counts per day, widget and country, spam blocked, failed emails. Optional `days`, `widget_id` |

```json
{
  "type": "signup_form",
  "title": "The Friday bake list",
  "description": "One email a week.",
  "fields": [{"name": "email", "label": "Email", "type": "email", "required": true, "max_length": 254}],
  "button_text": "Sign me up",
  "display": {"color": "#8a3b12", "success_message": "Thank you!"}
}
```

`type` is `signup_form`, `contact_form` or `popover`. Field `type` is `text`, `email`, `tel`,
`url` or `textarea`. A popover also takes `display.position` and `display.launcher_text`.

### Public

| Endpoint | What it does |
|---|---|
| `GET /widget.js?id={id}` | The loader the snippet points at |
| `GET /assets/widget.{hash}.js` | The widget code |
| `GET /widgets/{id}/config` | What the form looks like, with an ETag |
| `POST /submissions` | Store one submission |

```
curl -X POST http://localhost:8000/submissions -H "Content-Type: application/json" -H "Origin: http://localhost:5500" -d "{\"widget_id\": \"wgt_demo_signup\", \"fields\": {\"email\": \"ada@example.com\"}}"
```

Answers `201` with an id. Add an `Idempotency-Key` header (8 to 100 letters, digits, `-` or `_`)
to make retries safe: the same key returns the first submission with a `200`, and the same key
with different answers is a `409`.

## Limitations

- **One server process.** The rate limits live in memory, so they reset on a restart and would not
  be shared between several servers. That would need something like Redis.
- **SQLite is the default.** It is right for one machine, with one write at a time. Set `DATABASE_URL`
  to use PostgreSQL.
- **An email can arrive twice** if the server dies after sending it but before noting that it was sent.
- **The honeypot stops simple bots,** not one written for this form. A challenge would be next.
- **ip-api.com's free service has no HTTPS,** so visitor IPs travel to it unencrypted. The IP is
  not stored or logged by Hookline. Production should use a paid, encrypted provider.
- **Signup does not verify the email address.**
- **The dashboard only shows data.** Widgets are created through the API.

## License

[MIT](LICENSE)
