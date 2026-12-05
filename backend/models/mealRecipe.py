from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class MealRecipe(Base):
    """Recipe component and serving quantity selected for one scheduled meal."""
    __tablename__ = "meal_recipes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    meal_schedule_id: Mapped[int] = mapped_column(ForeignKey("meal_schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), nullable=False)
    portions: Mapped[int] = mapped_column(nullable=False)
