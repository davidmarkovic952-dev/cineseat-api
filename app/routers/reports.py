from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, func, select

from app.deps import AdminUser, DbSession
from app.models import Movie, Reservation, ReservationStatus, ReservedSeat, Seat, Showtime
from app.schemas import RevenueReport, ShowtimeReport

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/revenue", response_model=RevenueReport)
def revenue(date_from: datetime, date_to: datetime, db: DbSession, _: AdminUser) -> RevenueReport:
    """Capacity, seats sold and revenue for every showtime in the window.
    Cancelled reservations are excluded."""
    if date_to <= date_from:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "date_to must be after date_from")

    capacity = (
        select(Seat.hall_id, func.count(Seat.id).label("capacity"))
        .group_by(Seat.hall_id)
        .subquery()
    )
    # Revenue comes from what each reservation was actually charged, so a later
    # price change on the showtime does not rewrite history.
    paid = (
        select(
            Reservation.showtime_id,
            func.count(Reservation.id).label("reservations"),
            func.sum(Reservation.total_cents).label("revenue"),
        )
        .where(Reservation.status == ReservationStatus.confirmed)
        .group_by(Reservation.showtime_id)
        .subquery()
    )
    seats_sold = (
        select(ReservedSeat.showtime_id, func.count(ReservedSeat.id).label("seats"))
        .where(ReservedSeat.active.is_(True))
        .group_by(ReservedSeat.showtime_id)
        .subquery()
    )
    rows = db.execute(
        select(
            Showtime.id,
            Movie.title,
            Showtime.starts_at,
            capacity.c.capacity,
            func.coalesce(paid.c.reservations, 0),
            func.coalesce(paid.c.revenue, 0),
            func.coalesce(seats_sold.c.seats, 0),
        )
        .join(Movie, Movie.id == Showtime.movie_id)
        .join(capacity, capacity.c.hall_id == Showtime.hall_id)
        .outerjoin(paid, paid.c.showtime_id == Showtime.id)
        .outerjoin(seats_sold, seats_sold.c.showtime_id == Showtime.id)
        .where(and_(Showtime.starts_at >= date_from, Showtime.starts_at < date_to))
        .order_by(Showtime.starts_at)
    ).all()

    showtimes = [
        ShowtimeReport(
            showtime_id=sid,
            movie_title=title,
            starts_at=starts_at,
            capacity=cap,
            seats_sold=seats,
            occupancy_percent=round(100 * seats / cap, 1) if cap else 0.0,
            revenue_cents=int(revenue),
        )
        for sid, title, starts_at, cap, _res, revenue, seats in rows
    ]
    return RevenueReport(
        date_from=date_from,
        date_to=date_to,
        reservations=sum(r[4] for r in rows),
        seats_sold=sum(s.seats_sold for s in showtimes),
        revenue_cents=sum(s.revenue_cents for s in showtimes),
        showtimes=showtimes,
    )
