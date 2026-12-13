"""Create an admin account, or promote an existing user to admin.

python -m scripts.create_admin admin@cinema.com 'a-strong-password'
"""

import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Role, User
from app.security import hash_password


def main(email: str, password: str) -> None:
    email = email.lower()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, password_hash=hash_password(password))
            db.add(user)
        user.role = Role.admin
        db.commit()
    print(f"{email} is now an admin")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m scripts.create_admin EMAIL PASSWORD")
    main(sys.argv[1], sys.argv[2])
