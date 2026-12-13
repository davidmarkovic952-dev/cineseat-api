from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, DbSession
from app.models import Movie
from app.schemas import MovieIn, MovieOut, MovieUpdate

router = APIRouter(prefix="/movies", tags=["movies"])


@router.get("", response_model=list[MovieOut])
def list_movies(
    db: DbSession,
    genre: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[Movie]:
    query = select(Movie).order_by(Movie.title).limit(limit).offset(offset)
    if genre:
        query = query.where(Movie.genre.ilike(genre))
    return list(db.scalars(query))


@router.get("/{movie_id}", response_model=MovieOut)
def get_movie(movie_id: int, db: DbSession) -> Movie:
    movie = db.get(Movie, movie_id)
    if movie is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movie not found")
    return movie


@router.post("", response_model=MovieOut, status_code=status.HTTP_201_CREATED)
def create_movie(body: MovieIn, db: DbSession, _: AdminUser) -> Movie:
    movie = Movie(**body.model_dump())
    db.add(movie)
    db.commit()
    return movie


@router.patch("/{movie_id}", response_model=MovieOut)
def update_movie(movie_id: int, body: MovieUpdate, db: DbSession, _: AdminUser) -> Movie:
    movie = get_movie(movie_id, db)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(movie, field, value)
    db.commit()
    return movie


@router.delete("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_movie(movie_id: int, db: DbSession, _: AdminUser) -> None:
    movie = get_movie(movie_id, db)
    db.delete(movie)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Movie has showtimes; remove those first"
        ) from None
