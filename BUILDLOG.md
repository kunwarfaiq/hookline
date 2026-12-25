# Build log: how AI was used

**In short:** the code, tests and documents in this repository were written by an AI assistant
(Claude Code, model Claude Opus 5.6), working from the capstone brief on 2026-12-25. I made the
decisions listed below.

## My decisions

- The name Hookline, picked from four suggestions.
- SQLite instead of PostgreSQL, because Docker is not installed on my machine and the brief allows it.
- Putting it online with Render and Neon, chosen from a list of free hosts.
- A public repository from the first commit, with each finished part pushed as its own commit and
  named after what it does.

## Where AI was wrong, and what changed

| What happened | How it was found | What changed |
|---|---|---|
| A submission with broken unicode in a field **name** crashed the code that builds the error message, so bad input got a 500 instead of a 422 | A test that sends malformed payloads | Names are cleaned before they go into an error (`app/api/errors.py`) |
| The mock geo server crashed at startup on my PC. Python's built-in web server looks up the computer's full name, and mine is not valid UTF-8 | Running it for real. The tests could not have caught it | A small server class that skips the lookup (`scripts/local_server.py`) |
| The live check then waited two minutes for the server that had died | Same run | Waiting stops as soon as the process is gone |
| The first design said a repeated `Idempotency-Key` is noticed before the geo lookup. The code notices it after, inside the database transaction | Comparing the design with the code | The design was corrected. The transaction is the right place, because two retries can arrive at the same moment |
| A new test could fail at random, because the background worker could finish the job the test was editing | Reading the test again | That test runs without the worker |
| Deleting a widget while a visitor's submission was waiting for the geo lookup gave the visitor a 500 | Reading the finished code | The widget is checked again inside the transaction, so the answer is a 404. A test was added first and failed |
| The first test for "two workers never send the same email twice" passed even with the bug put back in, so it proved nothing | Breaking the code on purpose to see if the test would notice | A new test makes the two workers overlap every time. It fails with the bug and passes without it |
| The advice to read the visitor's IP from the last entry of `X-Forwarded-For` was wrong for Render | Reading what Render's users and staff say about it | The header is now a setting. On Render it is `CF-Connecting-IP` |
| Running the tests on parallel workers was slower, not faster | Measuring | Dropped it. The real cost was password hashing and disk flushes, now cheap in tests only |

## Risks that were checked on purpose

- uvicorn trusts `X-Forwarded-For` from localhost by default, which would let a script look like a new
  visitor on every request. It is switched off in `run.py`. A burst with a fake address each time still
  gets 429s.
- `<script>` and `<img onerror>` typed into a form show up as plain text on the dashboard. Checked in a
  real browser.
- Render sets `WEB_CONCURRENCY`, which would make uvicorn try to start several processes. `run.py` always
  starts one. CI starts the app with Render's own command and variables.
- A provider that accepts the call and never answers is cut off after 1.5 seconds.
