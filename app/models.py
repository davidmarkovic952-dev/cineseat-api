import enum
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Role(enum.StrEnum):
    admin = "admin"
    user = "user"


class ReservationStatus(enum.StrEnum):
    confirmed = "confirmed"
    cancelled = "cancelled"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"), default=Role.user)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Movie(Base):
    __tablename__ = "movies"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    genre: Mapped[str] = mapped_column(String(50), index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    poster_url: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (CheckConstraint("duration_minutes > 0", name="movie_duration_positive"),)


class Hall(Base):
    __tablename__ = "halls"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    seats: Mapped[list["Seat"]] = relationship(
        back_populates="hall", cascade="all, delete-orphan", order_by="(Seat.row, Seat.number)"
    )


class Seat(Base):
    __tablename__ = "seats"

    id: Mapped[int] = mapped_column(primary_key=True)
    hall_id: Mapped[int] = mapped_column(ForeignKey("halls.id", ondelete="CASCADE"))
    row: Mapped[str] = mapped_column(String(2))
    number: Mapped[int] = mapped_column(Integer)
    hall: Mapped[Hall] = relationship(back_populates="seats")

    __table_args__ = (UniqueConstraint("hall_id", "row", "number", name="seat_position_unique"),)


class Showtime(Base):
    __tablename__ = "showtimes"

    id: Mapped[int] = mapped_column(primary_key=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="RESTRICT"), index=True)
    hall_id: Mapped[int] = mapped_column(ForeignKey("halls.id", ondelete="RESTRICT"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price_cents: Mapped[int] = mapped_column(Integer)

    movie: Mapped[Movie] = relationship()
    hall: Mapped[Hall] = relationship()

    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="showtime_ends_after_start"),
        CheckConstraint("price_cents >= 0", name="showtime_price_non_negative"),
        # Two showtimes can never overlap in the same hall. Enforced by Postgres,
        # so it holds even when two admins schedule at the same moment.
        ExcludeConstraint(
            ("hall_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at")), "&&"),
            using="gist",
            name="showtime_no_overlap_in_hall",
        ),
    )


class Reservation(Base):
    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    showtime_id: Mapped[int] = mapped_column(
        ForeignKey("showtimes.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus, name="reservation_status"), default=ReservationStatus.confirmed
    )
    total_cents: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    showtime: Mapped[Showtime] = relationship()
    seats: Mapped[list["ReservedSeat"]] = relationship(
        back_populates="reservation", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="reservation_idempotency_unique"),
    )


class ReservedSeat(Base):
    __tablename__ = "reserved_seats"

    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"), index=True
    )
    showtime_id: Mapped[int] = mapped_column(ForeignKey("showtimes.id", ondelete="RESTRICT"))
    seat_id: Mapped[int] = mapped_column(ForeignKey("seats.id", ondelete="RESTRICT"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    reservation: Mapped[Reservation] = relationship(back_populates="seats")
    seat: Mapped[Seat] = relationship()

    __table_args__ = (
        # The core guarantee: a seat can be held by at most one active reservation
        # per showtime. Cancelled rows stay for history but no longer block the seat.
        Index(
            "seat_taken_once_per_showtime",
            "showtime_id",
            "seat_id",
            unique=True,
            postgresql_where=text("active"),
        ),
    )
