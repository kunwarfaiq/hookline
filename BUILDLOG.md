# Build log: how AI was used

**In short:** the code, tests and documents in this repository were written by an AI assistant
(Claude Code, model Claude Opus 5.6), working from the capstone brief on 2026-12-25. I made the
decisions listed below.

## My decisions

- The name Hookline, picked from four suggestions.
- SQLite instead of PostgreSQL, because Docker is not installed on my machine and the brief allows it.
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
| Running the tests on parallel workers was slower, not faster | Measuring | Dropped it. The real cost was password hashing and disk flushes, now cheap in tests only |

## Risks that were checked on purpose

- uvicorn trusts `X-Forwarded-For` from localhost by default, which would let a script look like a new
  visitor on every request. It is switched off in `run.py`. A burst with a fake address each time still
  gets 429s.
- `<script>` and `<img onerror>` typed into a form show up as plain text on the dashboard. Checked in a
  real browser.
- A provider that accepts the call and never answers is cut off after 1.5 seconds.
