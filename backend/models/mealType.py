from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

# A meal type can be something like "lunch at company", or "dinner at home", etc
class MealType(Base):
    __tablename__ = "meal_types"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")
