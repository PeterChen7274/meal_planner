from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class PreparedRecipeStock(Base):
    """Cooked servings available for future meals."""
    __tablename__ = "prepared_recipe_stocks"
    __table_args__ = (UniqueConstraint("recipe_id", name="uq_prepared_recipe_stock_recipe"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    portions: Mapped[int] = mapped_column(nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
