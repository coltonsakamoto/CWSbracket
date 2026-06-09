# ⚾ 2026 College World Series Bracket Challenge

A web app for running a pick'em pool for the 79th Men's College World Series
(Charles Schwab Field, Omaha — June 12–21/22, 2026).

## Features

- **Sign up / sign in** — email + password accounts (passwords hashed)
- **Fill out a bracket** — pick the 4 opening-game winners, the 2 bracket
  winners (Finals teams), and the national champion; editable until first
  pitch (Fri, June 12 @ 2:00 PM ET), locked after
- **Leaderboard** — live points and accuracy, with tie-aware ranking
- **Admin panel** — enter actual results as games finish; the leaderboard
  rescores instantly

## The 2026 field (set after Super Regionals)

| Bracket 1 | Bracket 2 |
|---|---|
| #16 West Virginia (45-15) | Oklahoma (38-22) |
| Troy (38-30) | #7 Alabama (42-19) |
| #5 North Carolina (50-12-1) | #3 Georgia (51-12) |
| Ole Miss (41-21) | #6 Texas (45-13) |

Opening games: WVU–Troy and UNC–Ole Miss on Fri 6/12; OU–Bama and UGA–Texas on Sat 6/13.

## Scoring

| Pick | Points |
|---|---|
| Each opening-game winner (×4) | 1 |
| Each bracket winner / Finals team (×2) | 3 |
| National champion | 5 |
| **Max** | **15** |

Ties are broken by accuracy (correct picks ÷ decided results).
The champion pick must be one of your two bracket winners (enforced
client- and server-side).

## Run it

```bash
pip install -r requirements.txt
python app.py            # http://localhost:5000
```

For production, set:

- `SECRET_KEY` — Flask session secret
- `ADMIN_EMAILS` — comma-separated admin emails (default: `coltonsak@gmail.com`)
- `DATABASE` — SQLite file path (default: `cws.db` next to `app.py`)
- `PORT` — listen port (default 5000)

and serve with something like `gunicorn app:app`.

## Updating results

Sign in with an admin email and open **Admin** in the nav. Set each result as
games end — opening games, bracket winners once each Finals berth is clinched,
and the champion after the best-of-3 Finals. Everything is rescored on save.
