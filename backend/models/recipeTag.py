import enum
from sqlalchemy import Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.database import Base

class Tag(str, enum.Enum):
    STANDARD_PROTEIN = "standard_protein"
    STANDARD_GREEN = "standard_green"
    SINGLE_UNIT = "single_unit"
    BROTH = "broth"
    SOUP = "soup"
    FROZEN_PROTEIN = "frozen_protein"
    FROZEN_MAIN = "frozen_main"
    RICE = "rice"
    NOODLE = "noodle"
    PASTA = "pasta"

class RecipeTag(Base):
    __tablename__ = "recipe_tags"
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True)
    tag: Mapped[Tag] = mapped_column(Enum(Tag), primary_key=True)
