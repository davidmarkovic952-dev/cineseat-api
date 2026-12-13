"""Many users race for the same seat at the same instant.

This is the bug that matters most in a booking system, so it is tested against
real Postgres with real parallel transactions, not mocked.
"""

import threading
from collections import Counter

from app.db import SessionLocal
from app.models import Role, User
from app.security import hash_password
from app.services.reservations import SeatsTaken, create_reservation

RACERS = 12  # stays under the default connection pool size (5 + 10 overflow)


def test_only_one_of_many_parallel_bookings_wins(showtime):
    with SessionLocal() as db:
        users = [
            User(
                email=f"racer{i}@example.com", password_hash=hash_password("x" * 8), role=Role.user
            )
            for i in range(RACERS)
        ]
        db.add_all(users)
        db.commit()
        user_ids = [u.id for u in users]

    seat = showtime["seat_ids"][0]
    start = threading.Barrier(RACERS)
    results: list[str] = []
    lock = threading.Lock()

    def attempt(user_id: int) -> None:
        with SessionLocal() as db:
            user = db.get(User, user_id)
            start.wait()  # release every thread at once
            try:
                create_reservation(db, user, showtime["id"], [seat])
                outcome = "won"
            except SeatsTaken:
                outcome = "taken"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=attempt, args=(uid,)) for uid in user_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert Counter(results) == {"won": 1, "taken": RACERS - 1}


def test_overlapping_multi_seat_bookings_never_split_a_seat(showtime):
    """Two groups grab overlapping blocks of seats at once: one block wins
    entirely, the other gets nothing (no half-booked groups)."""
    with SessionLocal() as db:
        a = User(email="a@example.com", password_hash=hash_password("x" * 8))
        b = User(email="b@example.com", password_hash=hash_password("x" * 8))
        db.add_all([a, b])
        db.commit()
        ids = (a.id, b.id)

    s = showtime["seat_ids"]
    blocks = {ids[0]: s[0:3], ids[1]: s[2:5]}  # share seat s[2]
    start = threading.Barrier(2)
    won: list[int] = []

    def attempt(user_id: int) -> None:
        with SessionLocal() as db:
            user = db.get(User, user_id)
            start.wait()
            try:
                create_reservation(db, user, showtime["id"], blocks[user_id])
                won.append(user_id)
            except SeatsTaken:
                pass

    threads = [threading.Thread(target=attempt, args=(uid,)) for uid in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(won) == 1
    with SessionLocal() as db:
        from app.services.reservations import taken_seat_ids

        assert taken_seat_ids(db, showtime["id"]) == set(blocks[won[0]])
