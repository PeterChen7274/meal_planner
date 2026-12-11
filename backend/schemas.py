from datetime import datetime, date
from pydantic import BaseModel, Field, model_validator, field_validator
from typing import Optional, Literal
from .models.recipeTag import Tag
from .models.cookSchedule import Time

class IngredientIn(BaseModel):
    name: str
    unit: str = "unit"
    life_days: int = Field(default=7, ge=1)
    restock_threshold: int = Field(default=0, ge=0)
class IngredientCreate(IngredientIn):
    starting_quantity: int = Field(default=0, ge=0)
class IngredientOut(IngredientIn):
    id: int
    stock: int = 0
    low_stock: bool = False
    soonest_expiry: datetime | None = None
    class Config: from_attributes = True
class RestockIn(BaseModel):
    quantity: int = Field(gt=0)
    idempotency_key: Optional[str] = None
class RecipeIngredientIn(BaseModel):
    ingredient_id: int
    quantity: int = Field(gt=0)
class RecipeIn(BaseModel):
    name: str
    description: str = ""
    default_yield: int = Field(default=1, gt=0)
    max_yield: int = Field(default=1, gt=0)
    effort: int = Field(default=1, ge=1)
    use_immediately: bool = False
    ingredients: list[RecipeIngredientIn] = []
    tags: list[Tag] = []

    @model_validator(mode="after")
    def validate_yields(self):
        if self.max_yield < self.default_yield:
            raise ValueError("max_yield must be greater than or equal to default_yield")
        return self

class RecipeOut(BaseModel):
    id: int
    name: str
    description: str
    default_yield: int
    max_yield: int
    effort: int
    use_immediately: bool
    ingredients: list[dict]
    tags: list[str]
class RecipeChoice(BaseModel):
    tag: Tag
    recipe_id: int

class GeneratedMeal(BaseModel):
    date: date
    time: Time
    description: str
    recipe_ids: list[int] = []
    portions: int = Field(default=1, gt=0)
    meal_id: int | None = None
    meal_type_id: int | None = None
    recipe_choices: list[RecipeChoice] = []
class MealIn(BaseModel):
    name: str
    description: str = ""
    composition: dict[Tag, int]

    @field_validator("composition")
    @classmethod
    def validate_composition(cls, value):
        if not value:
            raise ValueError("composition must include at least one recipe type")
        if any(quantity <= 0 for quantity in value.values()):
            raise ValueError("composition quantities must be positive")
        return value
class CookRecipeProposal(BaseModel):
    recipe_id: int
    portions: int = Field(gt=0)

class GeneratedCookSchedule(BaseModel):
    date: date
    time: Time
    description: str
    recipes: list[CookRecipeProposal] = Field(min_length=1)

class PlanGenerateIn(BaseModel):
    start_date: date
    days: int = Field(default=7, ge=1, le=14)
    meals_per_day: int = Field(default=2, ge=1, le=4)
    special_instructions: str | None = Field(default=None, max_length=4000)
    provider: Literal["local", "grok"] = "local"
class PlanProposalIn(BaseModel):
    start_date: date
    days: int = Field(default=7, ge=1, le=14)
    meals: list[GeneratedMeal]
    cook_schedules: list[GeneratedCookSchedule] = Field(default_factory=list)
class ScheduleOut(BaseModel):
    id: int
    description: str
    date: datetime
    time: Time
    status: str
    recipes: list[dict] = []
class PlanOut(BaseModel):
    id: int
    start_date: datetime
    end_date: datetime
    status: str
    meals: list[ScheduleOut]
    cooking: list[ScheduleOut]
