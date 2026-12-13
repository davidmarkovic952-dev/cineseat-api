"""Seat booking rules.

The database is the source of truth for "who holds which seat": a partial
unique index on reserved_seats(showtime_id, seat_id) WHERE active means two
transactions can never both commit the same seat. This module checks the
business rules up front so users get a clear error, then lets the index settle
any race that slips past the checks.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models import Reservation, ReservationStatus, ReservedSeat, Seat, Showtime, User


class BookingError(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFound(BookingError):
    status_code = 404


class SeatsTaken(BookingError):
    status_code = 409

    def __init__(self, seat_ids: list[int]):
        super().__init__(f"Seats already taken: {sorted(seat_ids)}")
        self.seat_ids = seat_ids


def _cutoff() -> datetime:
    return datetime.now(UTC) + timedelta(minutes=get_settings().booking_cutoff_minutes)


def taken_seat_ids(db: Session, showtime_id: int) -> set[int]:
    rows = db.scalars(
        select(ReservedSeat.seat_id).where(
            ReservedSeat.showtime_id == showtime_id, ReservedSeat.active.is_(True)
        )
    )
    return set(rows)


def _load(db: Session, reservation_id: int) -> Reservation:
    return db.scalars(
        select(Reservation)
        .where(Reservation.id == reservation_id)
        .options(selectinload(Reservation.seats).selectinload(ReservedSeat.seat))
    ).one()


def create_reservation(
    db: Session,
    user: User,
    showtime_id: int,
    seat_ids: list[int],
    idempotency_key: str | None = None,
) -> tuple[Reservation, bool]:
    """Book seats. Returns (reservation, created). created is False when an
    earlier request with the same idempotency key is replayed."""
    if idempotency_key:
        existing = db.scalar(
            select(Reservation).where(
                Reservation.user_id == user.id, Reservation.idempotency_key == idempotency_key
            )
        )
        if existing is not None:
            if existing.showtime_id != showtime_id or {s.seat_id for s in existing.seats} != set(
                seat_ids
            ):
                raise BookingError("Idempotency-Key was already used for a different booking")
            return _load(db, existing.id), False

    showtime = db.get(Showtime, showtime_id)
    if showtime is None:
        raise NotFound("Showtime not found")
    if showtime.starts_at <= _cutoff():
        raise BookingError("Booking is closed for this showtime")

    seats = db.scalars(select(Seat).where(Seat.id.in_(seat_ids))).all()
    if len(seats) != len(seat_ids) or any(s.hall_id != showtime.hall_id for s in seats):
        raise BookingError("One or more seats do not belong to this showtime's hall")

    already_taken = taken_seat_ids(db, showtime_id) & set(seat_ids)
    if already_taken:
        raise SeatsTaken(list(already_taken))

    reservation = Reservation(
        user_id=user.id,
        showtime_id=showtime_id,
        total_cents=showtime.price_cents * len(seat_ids),
        idempotency_key=idempotency_key,
        seats=[
            ReservedSeat(showtime_id=showtime_id, seat_id=seat.id, active=True) for seat in seats
        ],
    )
    db.add(reservation)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Someone else committed one of these seats between our check and our
        # commit. Re-read so the error names exactly which seats were lost.
        if "seat_taken_once_per_showtime" in str(exc.orig):
            lost = taken_seat_ids(db, showtime_id) & set(seat_ids)
            raise SeatsTaken(list(lost) or seat_ids) from None
        if "reservation_idempotency_unique" in str(exc.orig) and idempotency_key:
            return create_reservation(db, user, showtime_id, seat_ids, idempotency_key)
        raise
    return _load(db, reservation.id), True


def cancel_reservation(db: Session, user: User, reservation_id: int) -> Reservation:
    reservation = db.scalar(
        select(Reservation).where(Reservation.id == reservation_id).with_for_update()
    )
    if reservation is None or reservation.user_id != user.id:
        # Same answer for "missing" and "not yours", so ids can't be probed.
        raise NotFound("Reservation not found")
    if reservation.status == ReservationStatus.cancelled:
        return _load(db, reservation.id)
    if reservation.showtime.starts_at <= _cutoff():
        raise BookingError("Only upcoming reservations can be cancelled")

    reservation.status = ReservationStatus.cancelled
    reservation.cancelled_at = datetime.now(UTC)
    for seat in reservation.seats:
        seat.active = False
    db.commit()
    return _load(db, reservation.id)
