from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class CookRecipe(Base):
    __tablename__ = "cook_recipes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cook_id: Mapped[int] = mapped_column(ForeignKey("cook_schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), nullable=False)
    portion: Mapped[int] = mapped_column(nullable=False)
