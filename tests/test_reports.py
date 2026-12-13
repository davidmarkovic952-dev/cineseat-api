from datetime import timedelta


def test_revenue_report_counts_only_confirmed(client, admin, alice, make_user, showtime):
    s = showtime["seat_ids"]
    client.post(
        "/reservations", json={"showtime_id": showtime["id"], "seat_ids": s[:2]}, headers=alice
    )
    bob = make_user("bob@example.com")
    rid = client.post(
        "/reservations", json={"showtime_id": showtime["id"], "seat_ids": s[2:3]}, headers=bob
    ).json()["id"]
    client.post(f"/reservations/{rid}/cancel", headers=bob)

    start = showtime["starts_at"] - timedelta(hours=1)
    r = client.get(
        "/reports/revenue",
        params={"date_from": start.isoformat(), "date_to": (start + timedelta(days=1)).isoformat()},
        headers=admin,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["reservations"] == 1
    assert body["seats_sold"] == 2
    assert body["revenue_cents"] == 1200
    [row] = body["showtimes"]
    assert row["capacity"] == 6
    assert row["occupancy_percent"] == 33.3


def test_report_is_admin_only(client, alice, showtime):
    start = showtime["starts_at"]
    r = client.get(
        "/reports/revenue",
        params={"date_from": start.isoformat(), "date_to": (start + timedelta(days=1)).isoformat()},
        headers=alice,
    )
    assert r.status_code == 403
