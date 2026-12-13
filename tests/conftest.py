import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/cineseat_test"
)
os.environ.setdefault("JWT_SECRET", "test-secret-at-least-32-bytes-long-xx")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import Base, SessionLocal, engine
from app.main import app
from app.models import Role, User
from app.security import hash_password


@pytest.fixture(scope="session", autouse=True)
def schema() -> Iterator[None]:
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    yield
    tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _make_user(email: str, role: Role) -> User:
    with SessionLocal() as db:
        user = User(email=email, password_hash=hash_password("password123"), role=role)
        db.add(user)
        db.commit()
        return user


def _token(client: TestClient, email: str) -> dict[str, str]:
    r = client.post("/auth/login", data={"username": email, "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client: TestClient) -> dict[str, str]:
    _make_user("admin@cineseat.test", Role.admin)
    return _token(client, "admin@cineseat.test")


@pytest.fixture
def make_user(client: TestClient) -> Callable[[str], dict[str, str]]:
    def factory(email: str) -> dict[str, str]:
        _make_user(email, Role.user)
        return _token(client, email)

    return factory


@pytest.fixture
def alice(make_user) -> dict[str, str]:
    return make_user("alice@example.com")


@pytest.fixture
def showtime(client: TestClient, admin: dict[str, str]) -> dict:
    """A 2x3 hall (6 seats) with one showtime tomorrow at 600 cents a seat."""
    movie = client.post(
        "/movies",
        json={"title": "Dune", "genre": "Sci-Fi", "duration_minutes": 155},
        headers=admin,
    ).json()
    hall = client.post(
        "/halls", json={"name": "Hall 1", "rows": 2, "seats_per_row": 3}, headers=admin
    ).json()
    starts = (datetime.now(UTC) + timedelta(days=1)).replace(microsecond=0)
    st = client.post(
        "/showtimes",
        json={
            "movie_id": movie["id"],
            "hall_id": hall["id"],
            "starts_at": starts.isoformat(),
            "price_cents": 600,
        },
        headers=admin,
    ).json()
    seats = client.get(f"/showtimes/{st['id']}/seats").json()["seats"]
    return {
        "id": st["id"],
        "hall_id": hall["id"],
        "movie_id": movie["id"],
        "starts_at": starts,
        "seat_ids": [s["seat_id"] for s in seats],
    }
