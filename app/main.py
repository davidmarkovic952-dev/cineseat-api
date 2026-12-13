from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.routers import auth, halls, movies, reports, reservations, showtimes
from app.services.reservations import BookingError, SeatsTaken

app = FastAPI(
    title="CineSeat API",
    description="Cinema ticket booking: movies, showtimes, seat maps and reservations "
    "that can never double-book a seat.",
    version="1.0.0",
)

for router in (
    auth.router,
    movies.router,
    halls.router,
    showtimes.router,
    reservations.router,
    reports.router,
):
    app.include_router(router)


@app.exception_handler(BookingError)
def booking_error(_: Request, exc: BookingError) -> JSONResponse:
    body: dict = {"detail": exc.detail}
    if isinstance(exc, SeatsTaken):
        body["taken_seat_ids"] = sorted(exc.seat_ids)
    return JSONResponse(status_code=exc.status_code, content=body)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}
