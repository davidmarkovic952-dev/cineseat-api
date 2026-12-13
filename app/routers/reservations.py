from typing import Annotated

from fastapi import APIRouter, Header, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import Reservation, ReservedSeat
from app.schemas import ReservationIn, ReservationOut, ReservedSeatOut
from app.services import reservations as service

router = APIRouter(prefix="/reservations", tags=["reservations"])


def to_out(reservation: Reservation) -> ReservationOut:
    return ReservationOut(
        id=reservation.id,
        showtime_id=reservation.showtime_id,
        status=reservation.status,
        total_cents=reservation.total_cents,
        created_at=reservation.created_at,
        seats=[
            ReservedSeatOut(seat_id=rs.seat_id, row=rs.seat.row, number=rs.seat.number)
            for rs in sorted(reservation.seats, key=lambda rs: (rs.seat.row, rs.seat.number))
        ],
    )


@router.post("", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def reserve(
    body: ReservationIn,
    db: DbSession,
    user: CurrentUser,
    response: Response,
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
) -> ReservationOut:
    """Book seats. Send an Idempotency-Key header so a retried request
    (flaky mobile network, double click) never books twice."""
    reservation, created = service.create_reservation(
        db, user, body.showtime_id, body.seat_ids, idempotency_key
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return to_out(reservation)


@router.get("", response_model=list[ReservationOut])
def my_reservations(db: DbSession, user: CurrentUser) -> list[ReservationOut]:
    rows = db.scalars(
        select(Reservation)
        .where(Reservation.user_id == user.id)
        .options(selectinload(Reservation.seats).selectinload(ReservedSeat.seat))
        .order_by(Reservation.created_at.desc())
    )
    return [to_out(r) for r in rows]


@router.post("/{reservation_id}/cancel", response_model=ReservationOut)
def cancel(reservation_id: int, db: DbSession, user: CurrentUser) -> ReservationOut:
    return to_out(service.cancel_reservation(db, user, reservation_id))
