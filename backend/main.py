from datetime import date, datetime, time, timedelta
from contextlib import asynccontextmanager
import asyncio
from dotenv import load_dotenv
from uuid import uuid4
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, func, delete
from sqlalchemy.orm import Session
from .database import Base, engine, get_db, migrate_schema
from . import models
from .models import Ingredient, Stock, Recipe, RecipeIngredient, RecipeTag, InventoryTransaction, TransactionType, Plan, Status, MealSchedule, MealRecipe, MealComposition, Meal, MealType, MealTypeMatch, CookSchedule, CookRecipe, PreparedRecipeStock, Time
from .schemas import IngredientIn, IngredientCreate, RestockIn, RecipeIn, PlanGenerateIn, PlanProposalIn, MealIn
from .services.planner import GrokPlanner, LocalPlanner, build_context, build_planning_prompt, InventoryLedger

load_dotenv()

Base.metadata.create_all(bind=engine)
migrate_schema()

async def rollover_loop():
    while True:
        db = next(get_db())
        try:
            advance_due(db)
        finally:
            db.close()
        await asyncio.sleep(60)

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(rollover_loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

app = FastAPI(title="Meal Planning API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health(): return {"status":"ok"}

@app.post("/ingredients", status_code=201)
def create_ingredient(payload: IngredientCreate, db: Session=Depends(get_db)):
    if db.scalar(select(Ingredient).where(func.lower(Ingredient.name)==payload.name.lower())):
        raise HTTPException(409, "Ingredient already exists")
    obj=Ingredient(**payload.model_dump(exclude={"starting_quantity"}))
    db.add(obj); db.flush()
    if payload.starting_quantity:
        now=datetime.utcnow()
        db.add(Stock(ingredient_id=obj.id,quantity=payload.starting_quantity,created_at=now,expires_at=now+timedelta(days=obj.life_days)))
        db.add(InventoryTransaction(ingredient_id=obj.id,transaction_type=TransactionType.ADDITION,delta=payload.starting_quantity,idempotency_key=f"initial-stock-{uuid4()}"))
    db.commit(); db.refresh(obj); return ingredient_data(db,obj)

@app.get("/ingredients")
def list_ingredients(db: Session=Depends(get_db)):
    return [ingredient_data(db,i) for i in db.scalars(select(Ingredient).order_by(Ingredient.name)).all()]

@app.patch("/ingredients/{ingredient_id}")
def update_ingredient(ingredient_id:int, payload:IngredientIn, db:Session=Depends(get_db)):
    obj=db.get(Ingredient,ingredient_id)
    if not obj: raise HTTPException(404,"Ingredient not found")
    duplicate=db.scalar(select(Ingredient).where(func.lower(Ingredient.name)==payload.name.lower(),Ingredient.id!=ingredient_id))
    if duplicate: raise HTTPException(409,"Another ingredient already uses that name")
    # Updating ingredient metadata never changes the quantities or expiration dates of existing stock batches.
    for k,v in payload.model_dump().items(): setattr(obj,k,v)
    db.commit(); db.refresh(obj); return ingredient_data(db,obj)

@app.delete("/ingredients/{ingredient_id}", status_code=204)
def delete_ingredient(ingredient_id:int, db:Session=Depends(get_db)):
    obj=db.get(Ingredient,ingredient_id)
    if not obj: raise HTTPException(404,"Ingredient not found")
    if db.scalar(select(RecipeIngredient).where(RecipeIngredient.ingredient_id==ingredient_id)):
        raise HTTPException(409,"Ingredient is used by a recipe. Remove it from recipes before deleting it.")
    for row in db.scalars(select(Stock).where(Stock.ingredient_id==ingredient_id)):
        db.delete(row)
    for row in db.scalars(select(InventoryTransaction).where(InventoryTransaction.ingredient_id==ingredient_id)):
        db.delete(row)
    db.delete(obj); db.commit()

@app.post("/ingredients/{ingredient_id}/restock", status_code=201)
def restock(ingredient_id:int, payload:RestockIn, db:Session=Depends(get_db)):
    ing=db.get(Ingredient,ingredient_id)
    if not ing: raise HTTPException(404,"Ingredient not found")
    key=payload.idempotency_key or str(uuid4())
    if db.scalar(select(InventoryTransaction).where(InventoryTransaction.idempotency_key==key)): raise HTTPException(409,"Transaction key already processed")
    InventoryLedger.add_stock(db,ing,payload.quantity,key)
    return ingredient_data(db,ing)

@app.post("/ingredients/{ingredient_id}/adjust-stock", status_code=201)
def decrease_ingredient_stock(ingredient_id:int,payload:RestockIn,db:Session=Depends(get_db)):
    ingredient=db.get(Ingredient,ingredient_id)
    if not ingredient: raise HTTPException(404,"Ingredient not found")
    key=payload.idempotency_key or str(uuid4())
    if db.scalar(select(InventoryTransaction).where(InventoryTransaction.idempotency_key==key)):
        raise HTTPException(409,"Transaction key already processed")
    now=datetime.utcnow()
    batches=db.scalars(select(Stock).where(Stock.ingredient_id==ingredient_id,Stock.expires_at>now).order_by(Stock.expires_at,Stock.created_at,Stock.id)).all()
    available=sum(batch.quantity for batch in batches)
    if payload.quantity>available:
        raise HTTPException(409,f"Cannot decrease by {payload.quantity}; only {available} {ingredient.unit} is currently available")
    remaining=payload.quantity
    for batch in batches:
        removed=min(batch.quantity,remaining)
        batch.quantity-=removed
        remaining-=removed
        if batch.quantity==0:
            db.delete(batch)
        if remaining==0:
            break
    db.add(InventoryTransaction(ingredient_id=ingredient_id,transaction_type=TransactionType.ADJUSTMENT,delta=-payload.quantity,idempotency_key=key))
    db.commit()
    return ingredient_data(db,ingredient)

@app.post("/recipes",status_code=201)
def create_recipe(payload:RecipeIn, db:Session=Depends(get_db)):
    if db.scalar(select(Recipe).where(func.lower(Recipe.name)==payload.name.lower())): raise HTTPException(409,"Recipe already exists")
    for item in payload.ingredients:
        if not db.get(Ingredient,item.ingredient_id): raise HTTPException(404,f"Ingredient {item.ingredient_id} not found")
    obj=Recipe(name=payload.name,description=payload.description,default_yield=payload.default_yield,max_yield=payload.max_yield,effort=payload.effort,use_immediately=payload.use_immediately)
    db.add(obj); db.flush()
    for item in payload.ingredients: db.add(RecipeIngredient(recipe_id=obj.id,ingredient_id=item.ingredient_id,quantity=item.quantity))
    for tag in payload.tags: db.add(RecipeTag(recipe_id=obj.id,tag=tag))
    db.commit(); return recipe_data(db,obj)

@app.patch("/recipes/{recipe_id}")
def update_recipe(recipe_id:int, payload:RecipeIn, db:Session=Depends(get_db)):
    obj=db.get(Recipe,recipe_id)
    if not obj: raise HTTPException(404,"Recipe not found")
    duplicate=db.scalar(select(Recipe).where(func.lower(Recipe.name)==payload.name.lower(),Recipe.id!=recipe_id))
    if duplicate: raise HTTPException(409,"Another recipe already uses that name")
    if any(not db.get(Ingredient,item.ingredient_id) for item in payload.ingredients):
        raise HTTPException(404,"One or more ingredients were not found")
    scheduled=bool(db.scalar(select(CookRecipe.id).where(CookRecipe.recipe_id==recipe_id).limit(1)) or db.scalar(select(MealRecipe.id).where(MealRecipe.recipe_id==recipe_id).limit(1)))
    old_ingredients={(row.ingredient_id,row.quantity) for row in db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_id==recipe_id))}
    new_ingredients={(item.ingredient_id,item.quantity) for item in payload.ingredients}
    if scheduled and old_ingredients!=new_ingredients:
        raise HTTPException(409,"Ingredients for a scheduled recipe cannot be changed while plans reference it")
    prepared=db.scalar(select(PreparedRecipeStock).where(PreparedRecipeStock.recipe_id==recipe_id))
    if (scheduled or prepared) and payload.use_immediately != obj.use_immediately:
        raise HTTPException(409,"Use-immediately cannot be changed while plans or prepared servings reference the recipe")
    max_scheduled_batch=db.scalar(select(func.max(CookRecipe.portion)).where(CookRecipe.recipe_id==recipe_id)) or 0
    if payload.max_yield<max_scheduled_batch:
        raise HTTPException(409,f"Maximum yield cannot be lower than an existing scheduled batch ({max_scheduled_batch})")
    obj.name=payload.name; obj.description=payload.description; obj.default_yield=payload.default_yield
    obj.max_yield=payload.max_yield; obj.effort=payload.effort; obj.use_immediately=payload.use_immediately
    if old_ingredients!=new_ingredients:
        db.execute(delete(RecipeIngredient).where(RecipeIngredient.recipe_id==recipe_id))
        for item in payload.ingredients:
            db.add(RecipeIngredient(recipe_id=recipe_id,ingredient_id=item.ingredient_id,quantity=item.quantity))
    db.execute(delete(RecipeTag).where(RecipeTag.recipe_id==recipe_id))
    for tag in set(payload.tags): db.add(RecipeTag(recipe_id=recipe_id,tag=tag))
    db.commit(); db.refresh(obj); return recipe_data(db,obj)

@app.delete("/recipes/{recipe_id}", status_code=204)
def delete_recipe(recipe_id:int, db:Session=Depends(get_db)):
    obj=db.get(Recipe,recipe_id)
    if not obj: raise HTTPException(404,"Recipe not found")
    if db.scalar(select(CookRecipe.id).where(CookRecipe.recipe_id==recipe_id).limit(1)) or db.scalar(select(MealRecipe.id).where(MealRecipe.recipe_id==recipe_id).limit(1)):
        raise HTTPException(409,"Recipe is referenced by a plan schedule and cannot be deleted")
    db.execute(delete(RecipeIngredient).where(RecipeIngredient.recipe_id==recipe_id))
    db.execute(delete(RecipeTag).where(RecipeTag.recipe_id==recipe_id))
    db.execute(delete(PreparedRecipeStock).where(PreparedRecipeStock.recipe_id==recipe_id))
    db.delete(obj); db.commit()

@app.get("/recipes")
def list_recipes(db:Session=Depends(get_db)):
    return [recipe_data(db,r) for r in db.scalars(select(Recipe).order_by(Recipe.name)).all()]

@app.get("/recipes/{recipe_id}")
def get_recipe(recipe_id:int, db:Session=Depends(get_db)):
    obj=db.get(Recipe,recipe_id)
    if not obj: raise HTTPException(404,"Recipe not found")
    return recipe_data(db,obj)

@app.post("/plans/generate")
def generate_plan(payload:PlanGenerateIn, db:Session=Depends(get_db)):
    context=build_context(db)
    prompt=build_planning_prompt(context,payload.start_date,payload.days,payload.special_instructions or "")
    planner = GrokPlanner() if payload.provider == "grok" else LocalPlanner()
    try:
        generated=planner.generate(context,payload.start_date,payload.days,payload.meals_per_day,prompt,payload.special_instructions)
    except RuntimeError as exc:
        raise HTTPException(503 if "XAI_API_KEY" in str(exc) else 502, str(exc)) from exc
    return {"start_date":payload.start_date,"days":payload.days,"context":context,"prompt":prompt,**generated}

@app.get("/meals")
def list_meal_templates(db: Session=Depends(get_db)):
    return [meal_template_data(db, meal) for meal in db.scalars(select(Meal).order_by(Meal.name)).all()]

@app.post("/meals", status_code=201)
def create_meal_template(payload: MealIn, db: Session=Depends(get_db)):
    if db.scalar(select(Meal).where(func.lower(Meal.name)==payload.name.lower())):
        raise HTTPException(409,"A meal template already uses that name")
    obj=Meal(name=payload.name,description=payload.description)
    db.add(obj); db.flush()
    for tag, quantity in payload.composition.items():
        db.add(MealComposition(meal_id=obj.id,tag=tag,quantity=quantity))
    db.commit(); db.refresh(obj)
    return meal_template_data(db,obj)

@app.patch("/meals/{meal_id}")
def update_meal_template(meal_id:int,payload:MealIn,db:Session=Depends(get_db)):
    obj=db.get(Meal,meal_id)
    if not obj: raise HTTPException(404,"Meal template not found")
    duplicate=db.scalar(select(Meal).where(func.lower(Meal.name)==payload.name.lower(),Meal.id!=meal_id))
    if duplicate: raise HTTPException(409,"Another meal template already uses that name")
    obj.name=payload.name; obj.description=payload.description
    db.execute(delete(MealComposition).where(MealComposition.meal_id==meal_id))
    for tag,quantity in payload.composition.items():
        db.add(MealComposition(meal_id=meal_id,tag=tag,quantity=quantity))
    db.commit(); db.refresh(obj); return meal_template_data(db,obj)

@app.delete("/meals/{meal_id}",status_code=204)
def delete_meal_template(meal_id:int,db:Session=Depends(get_db)):
    obj=db.get(Meal,meal_id)
    if not obj: raise HTTPException(404,"Meal template not found")
    # Keep historical schedules intact while removing their link to the template.
    for schedule in db.scalars(select(MealSchedule).where(MealSchedule.meal_id==meal_id)):
        schedule.meal_id=None
    db.execute(delete(MealComposition).where(MealComposition.meal_id==meal_id))
    db.execute(delete(MealTypeMatch).where(MealTypeMatch.meal_id==meal_id))
    db.delete(obj); db.commit()

@app.post("/plans",status_code=201)
def create_plan(payload:PlanProposalIn, db:Session=Depends(get_db)):
    start=datetime.combine(payload.start_date,time.min)
    end=datetime.combine(payload.start_date+timedelta(days=payload.days),time.min)
    overlap=db.scalar(select(Plan).where(Plan.status!=Status.CANCELED,Plan.start_date < end,Plan.end_date > start))
    if overlap: raise HTTPException(409,"An active plan overlaps these dates")

    plan=Plan(start_date=start,end_date=end,status=Status.PROPOSED)
    db.add(plan); db.flush()
    # Meals and cooks are supplied independently by the planner. This route only
    # resolves meal templates and persists the two schedules; it never derives cooks.
    for meal in payload.meals:
        if meal.date < payload.start_date or meal.date >= payload.start_date+timedelta(days=payload.days):
            raise HTTPException(400,"Meal date is outside plan range")
        requirements={}
        if meal.meal_id is not None:
            template=db.get(Meal,meal.meal_id)
            if not template: raise HTTPException(404,f"Meal template {meal.meal_id} not found")
            components=db.scalars(select(MealComposition).where(MealComposition.meal_id==template.id)).all()
            choices={choice.tag:choice.recipe_id for choice in meal.recipe_choices}
            for component in components:
                recipe_id=choices.get(component.tag)
                if recipe_id is None:
                    candidates=db.scalars(select(Recipe).join(RecipeTag,RecipeTag.recipe_id==Recipe.id).where(RecipeTag.tag==component.tag).order_by(Recipe.effort,Recipe.id)).all()
                    if not candidates: raise HTTPException(400,f"No recipe matches type '{component.tag.value}' for meal '{template.name}'")
                    recipe_id=candidates[0].id
                recipe=db.get(Recipe,recipe_id)
                if not recipe: raise HTTPException(404,f"Recipe {recipe_id} not found")
                tag=db.scalar(select(RecipeTag.tag).where(RecipeTag.recipe_id==recipe_id,RecipeTag.tag==component.tag))
                if tag is None: raise HTTPException(400,f"Recipe {recipe_id} does not match type '{component.tag.value}'")
                requirements[recipe_id]=requirements.get(recipe_id,0)+component.quantity*meal.portions
            description=meal.description or template.name
            meal_id=template.id
        else:
            for recipe_id in meal.recipe_ids:
                if not db.get(Recipe,recipe_id): raise HTTPException(404,f"Recipe {recipe_id} not found")
                requirements[recipe_id]=requirements.get(recipe_id,0)+meal.portions
            description=meal.description
            meal_id=None
        if meal.meal_type_id is not None:
            meal_type=db.get(MealType,meal.meal_type_id)
            if not meal_type: raise HTTPException(404,f"Meal type {meal.meal_type_id} not found")
            if meal_id is not None and not db.scalar(select(MealTypeMatch).where(MealTypeMatch.meal_type_id==meal.meal_type_id,MealTypeMatch.meal_id==meal_id)):
                raise HTTPException(422,f"Meal template {meal_id} is not allowed for meal type {meal.meal_type_id}")
        dt=datetime.combine(meal.date,time(hour=12 if meal.time==Time.LUNCH else 18))
        schedule=MealSchedule(plan_id=plan.id,meal_id=meal_id,meal_type_id=meal.meal_type_id,portions=meal.portions,description=description,date=dt,time=meal.time,status=Status.PROPOSED)
        db.add(schedule); db.flush()
        for recipe_id,portions in requirements.items():
            db.add(MealRecipe(meal_schedule_id=schedule.id,recipe_id=recipe_id,portions=portions))

    for cook in payload.cook_schedules:
        if cook.date < payload.start_date or cook.date >= payload.start_date+timedelta(days=payload.days):
            raise HTTPException(400,"Cook date is outside plan range")
        dt=datetime.combine(cook.date,time(hour=11 if cook.time==Time.LUNCH else 17))
        schedule=CookSchedule(plan_id=plan.id,description=cook.description,date=dt,time=cook.time,status=Status.PROPOSED)
        db.add(schedule); db.flush()
        for item in cook.recipes:
            recipe=db.get(Recipe,item.recipe_id)
            if not recipe: raise HTTPException(404,f"Recipe {item.recipe_id} not found")
            if item.portions>recipe.max_yield:
                raise HTTPException(422,f"Cook batch for {recipe.name} exceeds max yield ({recipe.max_yield})")
            db.add(CookRecipe(cook_id=schedule.id,recipe_id=recipe.id,portion=item.portions))

    db.flush()
    shortages=validate_plan_schedule_coverage(db,plan.id)
    if shortages:
        db.rollback()
        raise HTTPException(422,{"message":"Cook schedules do not cover all scheduled meals","shortages":shortages})
    db.commit(); return plan_data(db,plan)

@app.get("/recipe-stock")
def list_prepared_recipe_stock(db: Session=Depends(get_db)):
    rows=db.scalars(select(PreparedRecipeStock).where(PreparedRecipeStock.portions>0)).all()
    return [{"recipe_id":r.recipe_id,"name":db.get(Recipe,r.recipe_id).name,"portions":r.portions,"updated_at":r.updated_at} for r in rows]

@app.get("/plans")
def list_plans(db:Session=Depends(get_db)):
    advance_due(db)
    return [plan_data(db,p) for p in db.scalars(select(Plan).order_by(Plan.start_date.desc())).all()]

@app.get("/plans/{plan_id}")
def get_plan(plan_id:int, db:Session=Depends(get_db)):
    advance_due(db)
    p=db.get(Plan,plan_id)
    if not p: raise HTTPException(404,"Plan not found")
    return plan_data(db,p)

@app.get("/plans/{plan_id}/days/{day}")
def plan_day(plan_id:int,day:date,db:Session=Depends(get_db)):
    advance_due(db)
    p=db.get(Plan,plan_id)
    if not p: raise HTTPException(404,"Plan not found")
    return {"plan_id":plan_id,"date":day,"meals":[schedule_data(db,s,False) for s in db.scalars(select(MealSchedule).where(MealSchedule.plan_id==plan_id,func.date(MealSchedule.date)==day).order_by(MealSchedule.date)).all()],"cooking":[schedule_data(db,s,True) for s in db.scalars(select(CookSchedule).where(CookSchedule.plan_id==plan_id,func.date(CookSchedule.date)==day).order_by(CookSchedule.date)).all()]}

@app.post("/plans/{plan_id}/confirm")
def confirm_plan(plan_id:int,db:Session=Depends(get_db)):
    p=db.get(Plan,plan_id)
    if not p: raise HTTPException(404,"Plan not found")
    if p.status==Status.CANCELED: raise HTTPException(409,"Canceled plan cannot be confirmed")
    p.status=Status.CONFIRMED
    db.commit(); return plan_data(db,p)

@app.post("/plans/{plan_id}/cancel")
def cancel_plan(plan_id:int,db:Session=Depends(get_db)):
    p=db.get(Plan,plan_id)
    if not p: raise HTTPException(404,"Plan not found")
    p.status=Status.CANCELED
    for model in (MealSchedule,CookSchedule):
        for s in db.scalars(select(model).where(model.plan_id==plan_id)): s.status=Status.CANCELED
    db.commit(); return plan_data(db,p)

@app.post("/schedules/advance")
def advance_schedules(db:Session=Depends(get_db)):
    return {"confirmed":advance_due(db)}

def advance_due(db):
    now=datetime.utcnow(); count=0
    # Cooking precedes eating, and cooked servings are held until a meal uses them.
    for schedule in db.scalars(select(CookSchedule).where(CookSchedule.date < now,CookSchedule.status==Status.PROPOSED).order_by(CookSchedule.date)):
        plan=db.get(Plan,schedule.plan_id)
        if not plan or plan.status != Status.CONFIRMED:
            continue
        links=db.scalars(select(CookRecipe).where(CookRecipe.cook_id==schedule.id)).all()
        needed={}
        for link in links:
            for ri in db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_id==link.recipe_id)):
                needed[ri.ingredient_id]=needed.get(ri.ingredient_id,0)+ri.quantity*link.portion
        batches={}; enough=True
        for ingredient_id,qty in needed.items():
            rows=db.scalars(select(Stock).where(Stock.ingredient_id==ingredient_id,Stock.expires_at>now).order_by(Stock.expires_at)).all()
            batches[ingredient_id]=rows
            if sum(row.quantity for row in rows)<qty: enough=False
        if not enough:
            continue
        for ingredient_id,qty in needed.items():
            remaining=qty
            for row in batches[ingredient_id]:
                used=min(row.quantity,remaining); row.quantity-=used; remaining-=used
                if row.quantity==0: db.delete(row)
                if remaining==0: break
            db.add(InventoryTransaction(ingredient_id=ingredient_id,transaction_type=TransactionType.CONSUMPTION,delta=-qty,idempotency_key=f"cook-{schedule.id}-{ingredient_id}"))
        for link in links:
            prepared=db.scalar(select(PreparedRecipeStock).where(PreparedRecipeStock.recipe_id==link.recipe_id))
            if prepared is None:
                prepared=PreparedRecipeStock(recipe_id=link.recipe_id,portions=0)
                db.add(prepared)
            prepared.portions+=link.portion
            prepared.updated_at=now
        schedule.status=Status.CONFIRMED; count+=1

    for schedule in db.scalars(select(MealSchedule).where(MealSchedule.date < now,MealSchedule.status==Status.PROPOSED).order_by(MealSchedule.date)):
        plan=db.get(Plan,schedule.plan_id)
        if not plan or plan.status != Status.CONFIRMED:
            continue
        requirements={}
        for link in db.scalars(select(MealRecipe).where(MealRecipe.meal_schedule_id==schedule.id)):
            requirements[link.recipe_id]=requirements.get(link.recipe_id,0)+link.portions
        prepared={}
        enough=True
        for recipe_id,portions in requirements.items():
            row=db.scalar(select(PreparedRecipeStock).where(PreparedRecipeStock.recipe_id==recipe_id))
            prepared[recipe_id]=row
            if row is None or row.portions<portions: enough=False
        if not enough:
            continue
        for recipe_id,portions in requirements.items():
            row=prepared[recipe_id]
            row.portions-=portions
            if row.portions==0:
                db.delete(row)
            else:
                row.updated_at=now
        schedule.status=Status.CONFIRMED; count+=1
    db.commit(); return count

def validate_plan_schedule_coverage(db, plan_id):
    """Return uncovered recipe servings after replaying this plan's cooks and meals in time order."""
    meals=db.scalars(select(MealSchedule).where(MealSchedule.plan_id==plan_id,MealSchedule.status!=Status.CANCELED).order_by(MealSchedule.date,MealSchedule.id)).all()
    cooks=db.scalars(select(CookSchedule).where(CookSchedule.plan_id==plan_id,CookSchedule.status!=Status.CANCELED).order_by(CookSchedule.date,CookSchedule.id)).all()
    requirements={}
    for meal in meals:
        rows=db.scalars(select(MealRecipe).where(MealRecipe.meal_schedule_id==meal.id)).all()
        requirements[meal.id]={row.recipe_id:requirements.get(meal.id,{}).get(row.recipe_id,0)+row.portions for row in rows}

    # Cooked servings for immediate-use recipes are attributed to the next matching meal only.
    immediate_for_meal={meal.id:{} for meal in meals}
    events=[]
    for cook in cooks:
        events.append((cook.date,0,cook))
    for meal in meals:
        events.append((meal.date,1,meal))
    for cook in cooks:
        for link in db.scalars(select(CookRecipe).where(CookRecipe.cook_id==cook.id)):
            recipe=db.get(Recipe,link.recipe_id)
            if not recipe or not recipe.use_immediately:
                continue
            remaining=link.portion
            for target in meals:
                need=requirements[target.id].get(recipe.id,0)
                assigned=immediate_for_meal[target.id].get(recipe.id,0)
                if target.date<cook.date or (target.date.date()!=cook.date.date()) or need<=assigned:
                    continue
                amount=min(remaining,need-assigned)
                immediate_for_meal[target.id][recipe.id]=assigned+amount
                remaining-=amount
                if remaining==0:
                    break

    available={row.recipe_id:row.portions for row in db.scalars(select(PreparedRecipeStock)).all()}
    for recipe_id in list(available):
        recipe=db.get(Recipe,recipe_id)
        if recipe and recipe.use_immediately:
            available[recipe_id]=0
    shortages=[]
    for _,kind,entry in sorted(events,key=lambda event:(event[0],event[1],event[2].id)):
        if kind==0:
            for link in db.scalars(select(CookRecipe).where(CookRecipe.cook_id==entry.id)):
                recipe=db.get(Recipe,link.recipe_id)
                if recipe and not recipe.use_immediately:
                    available[recipe.id]=available.get(recipe.id,0)+link.portion
            continue
        for recipe_id,needed in requirements[entry.id].items():
            recipe=db.get(Recipe,recipe_id)
            supply=immediate_for_meal[entry.id].get(recipe_id,0) if recipe and recipe.use_immediately else available.get(recipe_id,0)
            if supply<needed:
                shortages.append({"meal_schedule_id":entry.id,"recipe_id":recipe_id,"recipe_name":recipe.name if recipe else str(recipe_id),"required_portions":needed,"available_portions":supply,"shortfall":needed-supply})
            elif recipe and not recipe.use_immediately:
                available[recipe_id]=supply-needed
    return shortages


def ingredient_data(db,i):
    now=datetime.utcnow()
    active_stocks=select(Stock).where(Stock.ingredient_id==i.id,Stock.expires_at>now).subquery()
    qty=db.scalar(select(func.coalesce(func.sum(active_stocks.c.quantity),0))) or 0
    soonest_expiry=db.scalar(select(func.min(active_stocks.c.expires_at)))
    return {"id":i.id,"name":i.name,"unit":i.unit,"life_days":i.life_days,"restock_threshold":i.restock_threshold,"stock":qty,"low_stock":qty<=i.restock_threshold,"soonest_expiry":soonest_expiry}

def recipe_data(db,r):
    links=db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_id==r.id)).all()
    tags=db.scalars(select(RecipeTag).where(RecipeTag.recipe_id==r.id)).all()
    return {"id":r.id,"name":r.name,"description":r.description,"default_yield":r.default_yield,"max_yield":r.max_yield,"effort":r.effort,"use_immediately":r.use_immediately,"ingredients":[{"ingredient_id":x.ingredient_id,"name":db.get(Ingredient,x.ingredient_id).name,"quantity":x.quantity} for x in links],"tags":[x.tag.value for x in tags]}

def schedule_data(db,s,cooking):
    result={"id":s.id,"description":s.description,"date":s.date,"time":s.time.value,"status":s.status.value,"recipes":[]}
    if not cooking:
        result["meal_type_id"]=s.meal_type_id
    links=(db.scalars(select(CookRecipe).where(CookRecipe.cook_id==s.id)).all() if cooking else db.scalars(select(MealRecipe).where(MealRecipe.meal_schedule_id==s.id)).all())
    for link in links:
        r=db.get(Recipe,link.recipe_id)
        portions=link.portion if cooking else link.portions
        result["recipes"].append({"id":r.id,"name":r.name,"portions":portions,"ingredients":[{"ingredient_id":x.ingredient_id,"quantity":x.quantity*portions} for x in db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_id==r.id))]})
    return result

def plan_data(db,p):
    meals=db.scalars(select(MealSchedule).where(MealSchedule.plan_id==p.id).order_by(MealSchedule.date)).all()
    cooks=db.scalars(select(CookSchedule).where(CookSchedule.plan_id==p.id).order_by(CookSchedule.date)).all()
    return {"id":p.id,"start_date":p.start_date,"end_date":p.end_date,"status":p.status.value,"meals":[schedule_data(db,x,False) for x in meals],"cooking":[schedule_data(db,x,True) for x in cooks]}


def meal_template_data(db, meal):
    components=db.scalars(select(MealComposition).where(MealComposition.meal_id==meal.id)).all()
    return {"id":meal.id,"name":meal.name,"description":meal.description,"composition":[{"tag":c.tag.value,"quantity":c.quantity} for c in components]}
