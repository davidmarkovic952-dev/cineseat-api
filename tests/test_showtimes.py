from datetime import UTC, datetime, timedelta


def test_seat_map_starts_fully_available(client, showtime):
    r = client.get(f"/showtimes/{showtime['id']}/seats")
    assert r.status_code == 200
    body = r.json()
    assert body["available_count"] == 6
    assert [(s["row"], s["number"]) for s in body["seats"][:3]] == [("A", 1), ("A", 2), ("A", 3)]


def test_overlapping_showtime_in_same_hall_is_rejected(client, admin, showtime):
    overlapping = showtime["starts_at"] + timedelta(minutes=60)  # Dune runs 155 min
    r = client.post(
        "/showtimes",
        json={
            "movie_id": showtime["movie_id"],
            "hall_id": showtime["hall_id"],
            "starts_at": overlapping.isoformat(),
            "price_cents": 600,
        },
        headers=admin,
    )
    assert r.status_code == 409


def test_back_to_back_showtime_after_cleanup_is_allowed(client, admin, showtime):
    # 155 min film + 15 min cleanup buffer
    later = showtime["starts_at"] + timedelta(minutes=170)
    r = client.post(
        "/showtimes",
        json={
            "movie_id": showtime["movie_id"],
            "hall_id": showtime["hall_id"],
            "starts_at": later.isoformat(),
            "price_cents": 600,
        },
        headers=admin,
    )
    assert r.status_code == 201


def test_showtime_in_the_past_is_rejected(client, admin, showtime):
    r = client.post(
        "/showtimes",
        json={
            "movie_id": showtime["movie_id"],
            "hall_id": showtime["hall_id"],
            "starts_at": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            "price_cents": 600,
        },
        headers=admin,
    )
    assert r.status_code == 400


def test_naive_datetime_is_rejected(client, admin, showtime):
    r = client.post(
        "/showtimes",
        json={
            "movie_id": showtime["movie_id"],
            "hall_id": showtime["hall_id"],
            "starts_at": "2030-01-01T19:00:00",
            "price_cents": 600,
        },
        headers=admin,
    )
    assert r.status_code == 422


def test_list_showtimes_by_day(client, showtime):
    day = showtime["starts_at"].date().isoformat()
    r = client.get("/showtimes", params={"on": day})
    assert [s["id"] for s in r.json()] == [showtime["id"]]


def test_movie_with_showtimes_cannot_be_deleted(client, admin, showtime):
    r = client.delete(f"/movies/{showtime['movie_id']}", headers=admin)
    assert r.status_code == 409
