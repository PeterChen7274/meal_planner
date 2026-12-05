import enum
from datetime import datetime
from sqlalchemy import Enum, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Status(str, enum.Enum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    CANCELED = "canceled"

class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[Status] = mapped_column(Enum(Status), default=Status.PROPOSED, nullable=False)
