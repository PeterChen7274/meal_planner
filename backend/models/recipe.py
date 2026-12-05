from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base
class Recipe(Base):
    __tablename__ = "recipes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    default_yield: Mapped[int] = mapped_column(nullable=False, default=1)
    max_yield: Mapped[int] = mapped_column(nullable=False, default=1)
    effort: Mapped[int] = mapped_column(nullable=False, default=1)
    use_immediately: Mapped[bool] = mapped_column(default=False, nullable=False)
