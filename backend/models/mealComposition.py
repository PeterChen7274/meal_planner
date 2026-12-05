from sqlalchemy import Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
from .recipeTag import Tag

# What each meal is made of, ex: meal_a = 1 of recipe_type_1 + 2 of recipe_type_2
class MealComposition(Base):
    __tablename__ = "meal_compositions"
    meal_id: Mapped[int] = mapped_column(ForeignKey("meals.id", ondelete="CASCADE"), primary_key=True, index=True)
    tag: Mapped[Tag] = mapped_column(Enum(Tag), primary_key=True)
    quantity: Mapped[int] = mapped_column(nullable=False)
