# Put Hookline online for free

Two free services, neither with an end date: [Render](https://render.com) runs the app and the
bakery page, [Neon](https://neon.com) holds the database. If either one asks for a credit card, stop
and use the by-hand steps at the bottom.

## 1. Create the database

1. Sign up at neon.com and create a project. Choose the region **Europe (Frankfurt)**, the same one
   Render will use.
2. Click **Connect** and copy the connection string. It starts with `postgresql://`.

That string contains a password. Paste it into Render only, never into a file, a chat or GitHub.

## 2. Create the app

1. Sign up at render.com with GitHub.
2. Choose **New > Blueprint** and pick this repository. Render reads `render.yaml` and shows two
   services, `hookline` and `rosewood-bakery`.
3. Paste the connection string into `DATABASE_URL` and confirm.

The first start creates the tables and the demo data. If a name is already taken, Render adds a few
letters to the address, and everything still works.

## 3. Check it

1. Open the address of `rosewood-bakery`. The first visit can take a minute, see below. Send a form.
2. Open the address of `hookline` with `/dashboard` at the end. Log in as `bakery@example.com`. The
   password is in Render under **hookline > Environment > DEMO_PASSWORD**.
3. Your submission should be there, with the country you are in.

The country also proves something important: the server sees each visitor's own address. If every
submission showed the same foreign country, all visitors would be sharing one rate limit, and
`CLIENT_IP_HEADER` would need another value.

## Good to know

- **It falls asleep.** After 15 minutes without visitors, the next one waits about a minute. Open it
  yourself just before an interview.
- **Leads are kept** through restarts and new versions. `python -m scripts.seed` without
  `--if-missing` resets the two demo accounts.
- **New versions go online by themselves** once they are on `main` and CI has passed.
- **Strangers cannot create accounts,** because `SIGNUPS_OPEN` is `false`.
- **Emails are only written to the log.** Render's free plan blocks the usual mail ports.

## By hand, without the Blueprint

Create a **Web Service** and a **Static Site** from this repository, both on the free plan, and copy
the values from [render.yaml](../render.yaml). Make up your own `DEMO_PASSWORD`. For the static site,
set `HOOKLINE_URL` to the address of the web service, without a slash at the end.
