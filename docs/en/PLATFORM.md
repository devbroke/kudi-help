**English** · [Русский](../ru/PLATFORM.md) · [ქართული](../ka/PLATFORM.md)

# Report storage and the closed platform

Both parts are built and tested but **turned off by default**. Do not turn them on in production until a Georgian lawyer has reviewed them and at least one partner organisation has agreed in writing to use them. The reasons are in [THREAT_MODEL](THREAT_MODEL.md).

## Report storage in the bot

Without settings the bot forwards a report to a partner chat and keeps nothing. With `REPORTS_DB` it also writes one row per report to SQLite: city, district, species, situation type and the date. No text, photo, contact, user id or coordinates.

| Setting | Meaning |
|---|---|
| `PARTNERS_FILE` | YAML with partner chats (see `bot/partners.example.yaml`). Without it, reports are not accepted. |
| `REPORTS_DB` | Path to the SQLite file. Without it, nothing is stored. |

Daily jobs on the server:

```
python -m straylink_bot.store purge                       # deletes rows older than 180 days
python -m straylink_bot.store summary data/public/summary.json
```

The summary only counts weeks that ended at least 14 days ago, over the last 90 days. A district with fewer than 3 reports is merged into its city's "other"; a city with fewer than 3 is not shown. Commit the JSON and the website shows a table by district.

## Closed platform (T0–T3)

PostgreSQL 17 holds all rules: tiers, zones, invitations with two vouchers, rate limits, the audit log and encryption of exact points. The API role `straylink_api` can only call functions and cannot read tables. The web app (PWA, three languages) works on top of a small Starlette API.

| Tier | Who | Can |
|---|---|---|
| T0 | Anyone | Public counts by zone, delayed |
| T1 | Registered under a pseudonym | File a case (3 a day), see approved cases without exact points |
| T2 | Invited volunteer, 2 vouchers | Exact points in 1–3 own zones, confirm and close cases, invite into own zones |
| T3 | Coordinator | Everything in own cities, approve cases, revoke a branch, see alerts |

Sign-in uses a random access key shown once. No email or phone. A lost key means a new invitation.

### Running it

1. A VPS outside Georgia with PostgreSQL 17 and the `pgcrypto` extension. Apply `platform/db/*.sql` in order as a superuser.
2. Create a login role for the API and make it a member of `straylink_api`:
   `CREATE ROLE straylink_web LOGIN PASSWORD '...' IN ROLE straylink_api;`
3. Environment of the API:
   - `DATABASE_URL`: connection string of that role;
   - `POINT_KEY`: 32+ random characters that encrypt exact points; keep a copy offline, losing it makes all points unreadable;
   - `SESSION_SECRET`: 32+ random characters that sign cookies.
4. Start without access logs, behind HTTPS (Caddy or nginx):
   `pip install -r platform/api/requirements.txt`
   `cd platform/api && uvicorn straylink_platform.app:create_app --factory --no-access-log --host 127.0.0.1 --port 8000`
5. Create the first coordinator as the database superuser, then issue a key for them:
   `SELECT app.issue_key(app.bootstrap_coordinator('pseudonym', '{tbilisi}'));`
6. Daily cron as superuser: `SELECT app.forget_old_points();` removes exact points 45 days after a case is closed.

Tests: `cd platform && pip install -r requirements-test.txt && DATABASE_URL=postgresql://... pytest`. They drop and recreate the `app` schema, so use a throwaway database only.
