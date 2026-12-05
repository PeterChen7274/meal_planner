from datetime import datetime
from sqlalchemy import Enum, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
from .plan import Status
from .cookSchedule import Time

class MealSchedule(Base):
    __tablename__ = "meal_schedules"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True)
    meal_id: Mapped[int | None] = mapped_column(ForeignKey("meals.id", ondelete="SET NULL"), nullable=True)
    meal_type_id: Mapped[int | None] = mapped_column(ForeignKey("meal_types.id", ondelete="SET NULL"), nullable=True, index=True)
    portions: Mapped[int] = mapped_column(nullable=False, default=1)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    time: Mapped[Time] = mapped_column(Enum(Time), nullable=False, index=True)
    status: Mapped[Status] = mapped_column(Enum(Status), default=Status.PROPOSED, nullable=False)
