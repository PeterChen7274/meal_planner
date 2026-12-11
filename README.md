# Meal planning backend

FastAPI backend with SQLite by default. Set `DATABASE_URL` to use another SQLAlchemy-supported database. Start it from the repository root with:

```sh
uvicorn backend.main:app --reload
```

Interactive API docs are at `/docs`. The API supports ingredient and recipe management, stock restocking, plan generation, proposal creation, confirmation/cancellation, weekly plan views, and per-day details.

`POST /plans/generate` builds planning context from non-expired ingredient inventory, prepared servings, recipes, and meal templates. The planner dialog offers the deterministic `LocalPlanner` and xAI's `GrokPlanner`. Both return separate `meals` and `cook_schedules`; Grok output is parsed and checked against the plan schema before it is returned. The cook schedule is the provider's proposal; the API does not derive it from meals. Special instructions are included in the prompt. `POST /plans` stores both lists as proposed schedules; `POST /plans/{id}/confirm` accepts the plan. Confirmed schedules advance periodically. Cooking consumes ingredient stock using earliest-expiring batches, creates prepared recipe servings, and meals consume those servings. A schedule stays proposed when inventory is insufficient. `POST /schedules/advance` runs the same rollover immediately.

### Configure Grok

1. Create an xAI API key in the [xAI Console](https://console.x.ai/).
2. In the repository root, copy `.env.example` to `.env` and replace `your_xai_api_key_here` with the key. `.env` is ignored by Git; keep the key there and never put it in frontend code.
3. Install backend requirements (`pip install -r requirements.txt`) and restart the backend (`uvicorn backend.main:app --reload`). The app loads `.env` at startup.
4. In the plan generation dialog, select **Grok · xAI** and generate. `XAI_MODEL` in `.env` optionally changes the model; the default is `grok-4.7`.

The Grok adapter sends the prompt to xAI's Responses API and requests JSON output. An API key is required only when Grok is selected; local planning works without one. See xAI's [Responses API](https://docs.x.ai/developers/rest-api-reference/inference/responses) and [Structured Outputs guide](https://docs.grok.com/developers/model-capabilities/text/structured-outputs).

Meal templates can be managed with `GET /meals` and `POST /meals`. A template composition maps recipe tags to quantities (for example, `{"rice": 1, "standard_protein": 1, "standard_green": 2}`). A generated/proposed meal can carry `meal_id`, a meal serving count, and tag-to-recipe choices. A cook schedule has its own date, time, description, and recipe batches (`recipe_id` plus cooked portions); it can batch multiple recipes and cover meals later in the week. Each listed batch must be at most the recipe's `max_yield`. `use_immediately` recipes must be cooked on the day of a meal that needs them and their excess is not carried forward. Cooked servings are tracked by `/recipe-stock` and consumed when their scheduled meals advance.

Before saving a plan, the backend replays cook and meal schedules in chronological order and rejects any meal recipe shortfall with HTTP 422. Extra cooked servings are allowed.

`build_planning_prompt(context, start_date, days, special_instructions)` assembles the planning instructions and context as a prompt. The generation response includes this prompt and the selected provider's proposal. The context includes current ingredient quantities and earliest expiry, recipe tags/yields/effort, meal templates, meal types and allowed templates, and prepared recipe portions.
