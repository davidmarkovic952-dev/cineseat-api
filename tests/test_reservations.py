from datetime import UTC, datetime, timedelta

from app.db import SessionLocal
from app.models import Showtime


def book(client, headers, showtime_id, seat_ids, key=None):
    extra = {"Idempotency-Key": key} if key else {}
    return client.post(
        "/reservations",
        json={"showtime_id": showtime_id, "seat_ids": seat_ids},
        headers={**headers, **extra},
    )


def test_book_seats_and_see_them_taken(client, alice, showtime):
    r = book(client, alice, showtime["id"], showtime["seat_ids"][:2])
    assert r.status_code == 201
    assert r.json()["total_cents"] == 1200
    assert [(s["row"], s["number"]) for s in r.json()["seats"]] == [("A", 1), ("A", 2)]

    seat_map = client.get(f"/showtimes/{showtime['id']}/seats").json()
    assert seat_map["available_count"] == 4


def test_same_seat_cannot_be_booked_twice(client, alice, make_user, showtime):
    bob = make_user("bob@example.com")
    assert book(client, alice, showtime["id"], showtime["seat_ids"][:2]).status_code == 201

    r = book(client, bob, showtime["id"], showtime["seat_ids"][1:3])
    assert r.status_code == 409
    assert r.json()["taken_seat_ids"] == [showtime["seat_ids"][1]]


def test_seat_from_another_hall_is_rejected(client, admin, alice, showtime):
    other = client.post(
        "/halls", json={"name": "Hall 2", "rows": 1, "seats_per_row": 1}, headers=admin
    ).json()
    assert other["capacity"] == 1
    foreign_seat_id = max(showtime["seat_ids"]) + 1
    r = book(client, alice, showtime["id"], [foreign_seat_id])
    assert r.status_code == 400


def test_duplicate_seat_ids_in_one_request(client, alice, showtime):
    sid = showtime["seat_ids"][0]
    assert book(client, alice, showtime["id"], [sid, sid]).status_code == 422


def test_cancel_frees_the_seat_and_keeps_history(client, alice, make_user, showtime):
    r = book(client, alice, showtime["id"], showtime["seat_ids"][:1])
    rid = r.json()["id"]

    cancelled = client.post(f"/reservations/{rid}/cancel", headers=alice)
    assert cancelled.json()["status"] == "cancelled"

    bob = make_user("bob@example.com")
    assert book(client, bob, showtime["id"], showtime["seat_ids"][:1]).status_code == 201

    mine = client.get("/reservations", headers=alice).json()
    assert [r["status"] for r in mine] == ["cancelled"]


def test_cannot_cancel_someone_elses_reservation(client, alice, make_user, showtime):
    rid = book(client, alice, showtime["id"], showtime["seat_ids"][:1]).json()["id"]
    bob = make_user("bob@example.com")
    assert client.post(f"/reservations/{rid}/cancel", headers=bob).status_code == 404


def test_idempotency_key_replay_returns_same_reservation(client, alice, showtime):
    first = book(client, alice, showtime["id"], showtime["seat_ids"][:2], key="abc-123")
    again = book(client, alice, showtime["id"], showtime["seat_ids"][:2], key="abc-123")
    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    assert len(client.get("/reservations", headers=alice).json()) == 1


def test_idempotency_key_reused_for_different_seats(client, alice, showtime):
    book(client, alice, showtime["id"], showtime["seat_ids"][:1], key="abc-123")
    r = book(client, alice, showtime["id"], showtime["seat_ids"][1:2], key="abc-123")
    assert r.status_code == 400


def _move_showtime(showtime_id: int, starts_at: datetime) -> None:
    with SessionLocal() as db:
        st = db.get(Showtime, showtime_id)
        st.ends_at = starts_at + (st.ends_at - st.starts_at)
        st.starts_at = starts_at
        db.commit()


def test_booking_closes_shortly_before_start(client, alice, showtime):
    _move_showtime(showtime["id"], datetime.now(UTC) + timedelta(minutes=5))
    r = book(client, alice, showtime["id"], showtime["seat_ids"][:1])
    assert r.status_code == 400


def test_cannot_cancel_after_cutoff(client, alice, showtime):
    rid = book(client, alice, showtime["id"], showtime["seat_ids"][:1]).json()["id"]
    _move_showtime(showtime["id"], datetime.now(UTC) + timedelta(minutes=5))
    assert client.post(f"/reservations/{rid}/cancel", headers=alice).status_code == 400
