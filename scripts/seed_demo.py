"""Fill an empty database with demo data: an admin, two halls, three movies and
a week of evening showtimes.

    python -m scripts.seed_demo
"""

from datetime import UTC, datetime, time, timedelta
from string import ascii_uppercase

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Hall, Movie, Role, Seat, Showtime, User
from app.routers.showtimes import CLEANUP_BUFFER
from app.security import hash_password

MOVIES = [
    ("Dune: Part Two", "Sci-Fi", 166),
    ("Oppenheimer", "Drama", 180),
    ("Inside Out 2", "Animation", 96),
]
HALLS = [("Hall 1", 8, 12), ("Hall 2", 5, 10)]


def main() -> None:
    with SessionLocal() as db:
        if db.scalar(select(Movie.id).limit(1)) is not None:
            print("Database already has data, skipping")
            return

        db.add(
            User(
                email="admin@cineseat.dev",
                password_hash=hash_password("admin12345"),
                role=Role.admin,
            )
        )
        movies = [Movie(title=t, genre=g, duration_minutes=d, description="") for t, g, d in MOVIES]
        halls = [
            Hall(
                name=name,
                seats=[
                    Seat(row=ascii_uppercase[r], number=n)
                    for r in range(rows)
                    for n in range(1, per_row + 1)
                ],
            )
            for name, rows, per_row in HALLS
        ]
        db.add_all(movies + halls)
        db.flush()

        today = datetime.now(UTC).date()
        for day in range(1, 8):
            for i, hall in enumerate(halls):
                movie = movies[(day + i) % len(movies)]
                start = datetime.combine(today + timedelta(days=day), time(17, 0), tzinfo=UTC)
                for _ in range(2):
                    end = start + timedelta(minutes=movie.duration_minutes) + CLEANUP_BUFFER
                    db.add(
                        Showtime(
                            movie_id=movie.id,
                            hall_id=hall.id,
                            starts_at=start,
                            ends_at=end,
                            price_cents=700,
                        )
                    )
                    start = end
        db.commit()
    print("Seeded. Admin login: admin@cineseat.dev / admin12345")


if __name__ == "__main__":
    main()
