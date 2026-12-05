from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

# Each meal type have a list of meals allowed
class MealTypeMatch(Base):
    __tablename__ = "meal_type_matches"
    meal_type_id: Mapped[int] = mapped_column(ForeignKey("meal_types.id", ondelete="CASCADE"), primary_key=True, index=True)
    meal_id: Mapped[int] = mapped_column(ForeignKey("meals.id", ondelete="CASCADE"), primary_key=True)
