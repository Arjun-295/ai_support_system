from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy.orm import Session

from ..models.orm import Base

T = TypeVar("T", bound=Base)


class BaseRepository(Generic[T]):
    def __init__(self, session: Session, model: type[T]):
        self.session = session
        self.model = model

    def get(self, record_id: UUID) -> T | None:
        primary_key = next(iter(self.model.__table__.primary_key.columns))
        return self.session.get(self.model, record_id)

    def add(self, record: T) -> T:
        self.session.add(record)
        self.session.flush()
        return record

    def commit(self) -> None:
        self.session.commit()
