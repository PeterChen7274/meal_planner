from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

# A meal is a composition of recipes, there's no explicit meals, they're more like templates. 
class Meal(Base):
    __tablename__ = "meals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(200))
    