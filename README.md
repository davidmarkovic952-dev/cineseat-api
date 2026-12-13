# CineSeat API

[![CI](https://github.com/davidmarkovic952-dev/cineseat-api/actions/workflows/ci.yml/badge.svg)](https://github.com/davidmarkovic952-dev/cineseat-api/actions/workflows/ci.yml)

A cinema ticket booking backend in **Python / FastAPI / PostgreSQL**, built on the
[roadmap.sh Movie Reservation System](https://roadmap.sh/projects/movie-reservation-system) brief.

Users sign up, browse movies and showtimes, pick seats on a seat map and book them. Admins
manage movies, halls and the schedule, and get occupancy and revenue reports.

The interesting part is the one thing a booking system must never get wrong:
**two people can never end up with the same seat**, even when they click "Book" at the same millisecond.

## How double booking is prevented

Checking "is this seat free?" and then inserting a reservation is a race: two requests can both
see the seat as free and both insert. Locking in application code doesn't help once you run more
than one API instance. So the guarantee lives in the database:

```sql
CREATE UNIQUE INDEX seat_taken_once_per_showtime
    ON reserved_seats (showtime_id, seat_id)
    WHERE active;
```

- Every booked seat is a row in `reserved_seats`. Postgres rejects a second *active* row for the
  same seat and showtime, whichever transaction commits second loses.
- Cancelling flips `active` to false instead of deleting, so the seat becomes free again while the
  booking history stays intact.
- A multi-seat booking is one transaction: a group gets all its seats or none.
- The API still checks availability first, so normal conflicts get a friendly `409` naming the
  taken seats. The index only has to catch the real races.

`tests/test_concurrency.py` proves it against a real Postgres: 12 threads are released by a barrier
at the same instant and all try to book the same seat. Exactly one wins, the rest get `409`.
With the index removed the same test fails, with many users "owning" the seat.

The same idea protects the schedule. Two showtimes can't overlap in one hall, enforced by a
Postgres exclusion constraint over the time range:

```sql
EXCLUDE USING gist (hall_id WITH =, tstzrange(starts_at, ends_at) WITH &&)
```

## Other things worth a look

- **Idempotent booking.** Clients can send an `Idempotency-Key` header. A retried request (flaky
  network, double tap) returns the original reservation with `200` instead of booking again.
  Reusing a key for a different booking is rejected.
- **Booking cutoff.** Booking and cancelling close a configurable number of minutes before the
  showtime starts (`BOOKING_CUTOFF_MINUTES`, default 15).
- **Revenue that doesn't rewrite history.** Reports sum what each reservation was actually charged,
  so changing a showtime's price later doesn't change past revenue.
- **Ownership without leaks.** Cancelling someone else's reservation returns `404`, the same as a
  missing one, so reservation ids can't be probed.
- **Role safety.** Registration always creates a regular user. Admins are created from the CLI.
- **Migrations are checked in CI**: `alembic upgrade`, `alembic check` (models and migrations
  match), and `alembic downgrade`.

## Tech stack

FastAPI, SQLAlchemy 2.0, PostgreSQL 16, Alembic, Pydantic v2, JWT (PyJWT) with bcrypt,
pytest, Ruff, Docker Compose, GitHub Actions.

## Run it

```bash
docker compose up --build
docker compose exec api python -m scripts.seed_demo   # demo movies, halls, a week of showtimes
```

Open http://localhost:8000/docs for the interactive API docs.
Demo admin: `admin@cineseat.dev` / `admin12345`.

Without Docker (Python 3.12+ and a running Postgres):

```bash
pip install -e ".[dev]"
cp .env.example .env          # point DATABASE_URL at your database
alembic upgrade head
python -m scripts.seed_demo
uvicorn app.main:app --reload
```

Create a real admin account:

```bash
python -m scripts.create_admin you@example.com 'a-strong-password'
```

## Tests

```bash
createdb cineseat_test
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/cineseat_test pytest
```

27 tests cover auth and roles, scheduling rules, booking, cancellation, idempotency, the
cutoff window, reports and the concurrency races. They run against real Postgres because the
guarantees above are database features and a mock would not test them.

## API overview

| Method | Path | Who | What |
| --- | --- | --- | --- |
| POST | `/auth/register` | anyone | Create an account |
| POST | `/auth/login` | anyone | Get a JWT (OAuth2 password form) |
| GET | `/movies?genre=` | anyone | List movies |
| POST/PATCH/DELETE | `/movies` | admin | Manage movies |
| GET/POST | `/halls` | anyone / admin | List halls, create a hall with its seat grid |
| GET | `/showtimes?on=YYYY-MM-DD&movie_id=` | anyone | Showtimes for a day or upcoming |
| POST | `/showtimes` | admin | Schedule a showtime (overlaps rejected) |
| GET | `/showtimes/{id}/seats` | anyone | Seat map with availability |
| POST | `/reservations` | user | Book seats (optional `Idempotency-Key`) |
| GET | `/reservations` | user | My reservations |
| POST | `/reservations/{id}/cancel` | user | Cancel an upcoming reservation |
| GET | `/reports/revenue?date_from=&date_to=` | admin | Occupancy and revenue per showtime |

## Project layout

```
app/
  main.py               app, routers, error handling
  models.py             tables and the database-level guarantees
  services/reservations.py   booking and cancellation rules
  routers/              one module per resource
alembic/                migrations
scripts/                create_admin, seed_demo
tests/                  pytest suite, incl. concurrency tests
```

## License

MIT
