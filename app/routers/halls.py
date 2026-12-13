from string import ascii_uppercase

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, DbSession
from app.models import Hall, Seat
from app.schemas import HallIn, HallOut

router = APIRouter(prefix="/halls", tags=["halls"])


@router.get("", response_model=list[HallOut])
def list_halls(db: DbSession) -> list[HallOut]:
    rows = db.execute(
        select(Hall.id, Hall.name, func.count(Seat.id))
        .outerjoin(Seat)
        .group_by(Hall.id)
        .order_by(Hall.name)
    )
    return [HallOut(id=i, name=n, capacity=c) for i, n, c in rows]


@router.post("", response_model=HallOut, status_code=status.HTTP_201_CREATED)
def create_hall(body: HallIn, db: DbSession, _: AdminUser) -> HallOut:
    hall = Hall(
        name=body.name,
        seats=[
            Seat(row=ascii_uppercase[r], number=n)
            for r in range(body.rows)
            for n in range(1, body.seats_per_row + 1)
        ],
    )
    db.add(hall)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A hall with this name exists") from None
    return HallOut(id=hall.id, name=hall.name, capacity=len(hall.seats))
