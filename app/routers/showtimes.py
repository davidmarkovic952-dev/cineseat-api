from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, DbSession
from app.models import Hall, Movie, Seat, Showtime
from app.schemas import SeatMap, SeatState, ShowtimeIn, ShowtimeOut
from app.services.reservations import taken_seat_ids

router = APIRouter(prefix="/showtimes", tags=["showtimes"])

# Time between screenings for cleaning and letting the audience out.
CLEANUP_BUFFER = timedelta(minutes=15)


@router.get("", response_model=list[ShowtimeOut])
def list_showtimes(
    db: DbSession, on: date | None = None, movie_id: int | None = None
) -> list[Showtime]:
    """Upcoming showtimes, optionally for one day and/or one movie."""
    query = select(Showtime).order_by(Showtime.starts_at)
    if on is not None:
        day_start = datetime.combine(on, time.min, tzinfo=UTC)
        query = query.where(
            Showtime.starts_at >= day_start, Showtime.starts_at < day_start + timedelta(days=1)
        )
    else:
        query = query.where(Showtime.starts_at >= datetime.now(UTC))
    if movie_id is not None:
        query = query.where(Showtime.movie_id == movie_id)
    return list(db.scalars(query))


@router.post("", response_model=ShowtimeOut, status_code=status.HTTP_201_CREATED)
def create_showtime(body: ShowtimeIn, db: DbSession, _: AdminUser) -> Showtime:
    movie = db.get(Movie, body.movie_id)
    if movie is None or db.get(Hall, body.hall_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie or hall not found")
    if body.starts_at <= datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Showtime must be in the future")

    showtime = Showtime(
        movie_id=movie.id,
        hall_id=body.hall_id,
        starts_at=body.starts_at,
        ends_at=body.starts_at + timedelta(minutes=movie.duration_minutes) + CLEANUP_BUFFER,
        price_cents=body.price_cents,
    )
    db.add(showtime)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "showtime_no_overlap_in_hall" in str(exc.orig):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Hall is already booked for another showtime then"
            ) from None
        raise
    return showtime


@router.get("/{showtime_id}/seats", response_model=SeatMap)
def seat_map(showtime_id: int, db: DbSession) -> SeatMap:
    showtime = db.get(Showtime, showtime_id)
    if showtime is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Showtime not found")
    taken = taken_seat_ids(db, showtime_id)
    seats = db.scalars(
        select(Seat).where(Seat.hall_id == showtime.hall_id).order_by(Seat.row, Seat.number)
    ).all()
    states = [
        SeatState(seat_id=s.id, row=s.row, number=s.number, available=s.id not in taken)
        for s in seats
    ]
    return SeatMap(
        showtime_id=showtime_id,
        available_count=sum(s.available for s in states),
        seats=states,
    )
