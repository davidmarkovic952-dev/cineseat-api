def test_register_login_and_me(client):
    r = client.post("/auth/register", json={"email": "Bob@Example.com", "password": "s3cretpass"})
    assert r.status_code == 201
    assert r.json()["role"] == "user"
    assert r.json()["email"] == "bob@example.com"

    login = client.post(
        "/auth/login", data={"username": "bob@example.com", "password": "s3cretpass"}
    )
    token = login.json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "bob@example.com"


def test_duplicate_email_is_rejected(client):
    body = {"email": "bob@example.com", "password": "s3cretpass"}
    assert client.post("/auth/register", json=body).status_code == 201
    assert client.post("/auth/register", json=body).status_code == 409


def test_wrong_password(client):
    client.post("/auth/register", json={"email": "bob@example.com", "password": "s3cretpass"})
    r = client.post("/auth/login", data={"username": "bob@example.com", "password": "nope-nope"})
    assert r.status_code == 401


def test_register_cannot_choose_admin_role(client):
    r = client.post(
        "/auth/register",
        json={"email": "sneaky@example.com", "password": "s3cretpass", "role": "admin"},
    )
    assert r.status_code == 201
    assert r.json()["role"] == "user"


def test_bad_token(client):
    r = client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_regular_user_cannot_use_admin_endpoints(client, alice):
    r = client.post(
        "/movies", json={"title": "X", "genre": "Drama", "duration_minutes": 90}, headers=alice
    )
    assert r.status_code == 403
