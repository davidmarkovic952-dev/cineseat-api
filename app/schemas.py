from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import ReservationStatus, Role


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth -------------------------------------------------------------------


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(ORM):
    id: int
    email: EmailStr
    role: Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- movies -----------------------------------------------------------------


class MovieIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    genre: str = Field(min_length=1, max_length=50)
    duration_minutes: int = Field(gt=0, le=600)
    poster_url: str | None = None


class MovieUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    genre: str | None = Field(default=None, min_length=1, max_length=50)
    duration_minutes: int | None = Field(default=None, gt=0, le=600)
    poster_url: str | None = None


class MovieOut(ORM):
    id: int
    title: str
    description: str
    genre: str
    duration_minutes: int
    poster_url: str | None


# --- halls ------------------------------------------------------------------


class HallIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    rows: int = Field(gt=0, le=26, description="Rows are labelled A, B, C ...")
    seats_per_row: int = Field(gt=0, le=50)


class HallOut(ORM):
    id: int
    name: str
    capacity: int


# --- showtimes --------------------------------------------------------------


class ShowtimeIn(BaseModel):
    movie_id: int
    hall_id: int
    starts_at: datetime
    price_cents: int = Field(ge=0)

    @field_validator("starts_at")
    @classmethod
    def must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("starts_at must include a timezone, e.g. 2027-01-10T19:30:00+01:00")
        return value


class ShowtimeOut(ORM):
    id: int
    movie_id: int
    hall_id: int
    starts_at: datetime
    ends_at: datetime
    price_cents: int


class SeatState(BaseModel):
    seat_id: int
    row: str
    number: int
    available: bool


class SeatMap(BaseModel):
    showtime_id: int
    available_count: int
    seats: list[SeatState]


# --- reservations -----------------------------------------------------------


class ReservationIn(BaseModel):
    showtime_id: int
    seat_ids: list[int] = Field(min_length=1, max_length=10)

    @field_validator("seat_ids")
    @classmethod
    def no_duplicate_seats(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("seat_ids contains duplicates")
        return value


class ReservedSeatOut(BaseModel):
    seat_id: int
    row: str
    number: int


class ReservationOut(BaseModel):
    id: int
    showtime_id: int
    status: ReservationStatus
    total_cents: int
    created_at: datetime
    seats: list[ReservedSeatOut]


# --- reports ----------------------------------------------------------------


class ShowtimeReport(BaseModel):
    showtime_id: int
    movie_title: str
    starts_at: datetime
    capacity: int
    seats_sold: int
    occupancy_percent: float
    revenue_cents: int


class RevenueReport(BaseModel):
    date_from: datetime
    date_to: datetime
    reservations: int
    seats_sold: int
    revenue_cents: int
    showtimes: list[ShowtimeReport]
