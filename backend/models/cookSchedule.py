import enum
from datetime import datetime
from sqlalchemy import Enum, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
from .plan import Status

class Time(str, enum.Enum):
    LUNCH = "lunch"
    DINNER = "dinner"

class CookSchedule(Base):
    __tablename__ = "cook_schedules"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    time: Mapped[Time] = mapped_column(Enum(Time), nullable=False)
    status: Mapped[Status] = mapped_column(Enum(Status), default=Status.PROPOSED, nullable=False)
