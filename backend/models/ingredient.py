from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
class Ingredient(Base):
    __tablename__ = "ingredients"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(100), nullable=False, default="unit")
    life_days: Mapped[int] = mapped_column(nullable=False, default=7)
    restock_threshold: Mapped[int] = mapped_column(nullable=False, default=0)
