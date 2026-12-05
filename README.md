# Meal planning backend

FastAPI backend with SQLite by default. Set `DATABASE_URL` to use another SQLAlchemy-supported database. Start it from the repository root with:

```sh
uvicorn backend.main:app --reload
```

Interactive API docs are at `/docs`. The API supports ingredient and recipe management, stock restocking, plan generation, proposal creation, confirmation/cancellation, weekly plan views, and per-day details.

`POST /plans/generate` builds planning context from non-expired ingredient inventory, prepared servings, recipes, and meal templates, then calls a provider implementing `generate(context, start_date, days, meals_per_day, special_instructions)`. The provider returns separate `meals` and `cook_schedules` lists. The cook schedule is the planner’s proposal; the API does not derive it from meals. `special_instructions` is passed through to the provider for natural language constraints. The included `LocalPlanner` is deterministic starter behavior; replace it with an AI adapter to interpret those instructions and optimize effort/yield. `POST /plans` stores both lists as proposed schedules; `POST /plans/{id}/confirm` accepts the plan. Confirmed schedules advance periodically. Cooking consumes ingredient stock using earliest-expiring batches, creates prepared recipe servings, and meals consume those servings. A schedule stays proposed when inventory is insufficient. `POST /schedules/advance` runs the same rollover immediately.

Meal templates can be managed with `GET /meals` and `POST /meals`. A template composition maps recipe tags to quantities (for example, `{"rice": 1, "standard_protein": 1, "standard_green": 2}`). A generated/proposed meal can carry `meal_id`, a meal serving count, and tag-to-recipe choices. A cook schedule has its own date, time, description, and recipe batches (`recipe_id` plus cooked portions); it can batch multiple recipes and cover meals later in the week. Each listed batch must be at most the recipe's `max_yield`. `use_immediately` recipes must be cooked on the day of a meal that needs them and their excess is not carried forward. Cooked servings are tracked by `/recipe-stock` and consumed when their scheduled meals advance.

Before saving a plan, the backend replays cook and meal schedules in chronological order and rejects any meal recipe shortfall with HTTP 422. Extra cooked servings are allowed.

`build_planning_prompt(context, start_date, days, special_instructions)` assembles the planning instructions and context as a prompt. `POST /plans/generate` returns this prompt alongside the deterministic starter proposal, so it can be inspected or passed to an AI-backed `PlanningProvider`. The context includes current ingredient quantities and earliest expiry, recipe tags/yields/effort, meal templates, meal types and allowed templates, and prepared recipe portions.
