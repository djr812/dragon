import sqlite3
import os
import secrets
import uuid
from datetime import timedelta, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

import database
import ecalendar

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

load_dotenv(BASE_DIR / ".env")

APP_PASSWORD = os.getenv("DRAGON_PASSWORD", "")
SECRET_KEY = os.getenv("DRAGON_SECRET_KEY", "")
if not APP_PASSWORD or not SECRET_KEY:
    raise RuntimeError("DRAGON_PASSWORD and DRAGON_SECRET_KEY must be set in .env")

SESSION_COOKIE = "dragon_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days
PUBLIC_PATHS = {"/login", "/api/login", "/api/logout", "/manifest.json"}
serializer = URLSafeTimedSerializer(SECRET_KEY)

app = FastAPI(title="Dragon Hub")
database.init_db()
database.seed_defaults()


def is_authenticated(request: Request) -> bool:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return False
    try:
        data = serializer.loads(token, max_age=SESSION_MAX_AGE)
        return data.get("auth") is True
    except (BadSignature, SignatureExpired):
        return False


def remove_upload_file(image_path: Optional[str]):
    if not image_path:
        return
    filename = Path(image_path).name
    target = UPLOAD_DIR / filename
    if target.is_file():
        target.unlink()


def normalize_aisle(value: Optional[str]) -> Optional[str]:
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if cleaned.isdigit():
        return f"Aisle {cleaned}"
    return cleaned


def _format_ingredient_text(ing: Any) -> str:
    if isinstance(ing, str):
        return ing.strip()
    if not isinstance(ing, dict):
        return ""
    qty = str(ing.get("dosage") or ing.get("quantity") or ing.get("amount") or "").strip()
    unit = str(ing.get("unit") or "").strip()
    name = str(ing.get("name") or ing.get("ingredientName") or ing.get("content") or "").strip()
    return " ".join(p for p in (qty, unit, name) if p).strip()


def _match_grocery_item(ingredient_text: str, groceries: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    needle = ingredient_text.strip().lower()
    if not needle:
        return None
    for g in groceries:
        if (g.get("item_name") or "").strip().lower() == needle:
            return g
    best = None
    best_len = 0
    for g in groceries:
        gname = (g.get("item_name") or "").strip().lower()
        if len(gname) >= 3 and (gname in needle or needle in gname):
            if len(gname) > best_len:
                best = g
                best_len = len(gname)
    return best


@app.middleware("http")
async def require_login_middleware(request: Request, call_next):
    path = request.url.path
    if path in PUBLIC_PATHS or is_authenticated(request):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse(status_code=401, content={"detail": "Not authenticated"})
    return RedirectResponse(url="/login", status_code=303)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class LoginRequest(BaseModel):
    password: str


class GroceryCreate(BaseModel):
    item_name: str
    category: str = "Pantry"
    store: str = "Woolworths"
    aisle: Optional[str] = None
    quantity: str = "1"


class GroceryUpdate(BaseModel):
    item_name: str
    category: str
    store: str = "Woolworths"
    aisle: Optional[str] = None
    quantity: str


class AisleUpdate(BaseModel):
    aisle: Optional[str] = None


class ECalendarCompleteRequest(BaseModel):
    eventId: str = ""
    taskMode: int = 0
    routineSourceEventId: Optional[str] = None
    routineInstanceDate: Optional[str] = None
    routinePeriod: Optional[int] = 1
    startDatetime: Optional[str] = None
    version: int = 0
    targetCompletedStatus: int
    completeUserCalendarCategoryId: str
    taskTimeoutPenaltyStarPercent: str = "0"
    taskTimeoutPenaltyStarCount: str = "0"
    taskTimeoutStatus: str = "0"


class MealPlanCreate(BaseModel):
    date: str
    recipeName: str
    mealCategoryId: Optional[str] = None
    mealRecipeId: Optional[str] = None
    mealRemark: str = ""


class RecipeSave(BaseModel):
    recipeName: str
    recipeDesc: str = ""
    servings: int = 4
    ingredients: List[Dict[str, Any]] = []
    steps: List[Dict[str, Any]] = []
    mealRecipeId: Optional[str] = None
    version: Optional[int] = None


class ShoppingAddItem(BaseModel):
    item_name: str
    matched_grocery_id: Optional[int] = None


class ShoppingAddRequest(BaseModel):
    items: List[ShoppingAddItem]


class CleaningTaskCreate(BaseModel):
    room: str
    parent_task: str = ""
    title: str
    frequency: str = "weekly"
    stars: int = 1
    assigned_member_id: Optional[str] = None
    is_active: int = 1
    sort_order: int = 0


class CleaningTaskUpdate(BaseModel):
    room: str
    parent_task: str = ""
    title: str
    frequency: str = "weekly"
    stars: int = 1
    assigned_member_id: Optional[str] = None
    is_active: int = 1
    sort_order: int = 0


class CleaningBulkImport(BaseModel):
    tasks: List[CleaningTaskCreate]


class CleaningPushRequest(BaseModel):
    member_id: Optional[str] = None
    start_date: Optional[str] = None


class RewardSaveRequest(BaseModel):
    title: str
    exchangeQuantity: int
    memberIds: List[str]
    description: str = ""
    emoji: Optional[str] = None
    isRepeatable: int = 1


class StarGiveRequest(BaseModel):
    memberIds: List[str]
    starCount: int
    remark: str = ""


class ChoreCreate(BaseModel):
    title: str
    points: int = 10
    frequency: str = "daily"


class ChoreLogCreate(BaseModel):
    chore_id: int
    user_id: int
    points_earned: Optional[int] = None


# --- AUTH ROUTES ---
@app.get("/login")
def serve_login(request: Request):
    if is_authenticated(request):
        return RedirectResponse(url="/", status_code=303)
    return FileResponse(STATIC_DIR / "login.html")


@app.post("/api/login")
def api_login(payload: LoginRequest, request: Request, response: Response):
    if not secrets.compare_digest(payload.password, APP_PASSWORD):
        raise HTTPException(status_code=401, detail="Invalid password")

    token = serializer.dumps({"auth": True})
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto") == "https"
    )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=is_https,
    )
    return {"status": "ok"}


@app.post("/api/logout")
def api_logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE)
    return {"status": "logged_out"}


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


# --- GROCERY LIST API ---
@app.get("/api/groceries")
def list_groceries():
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM grocery_items ORDER BY is_checked ASC, category ASC, item_name COLLATE NOCASE ASC"
        ).fetchall()
        return [dict(r) for r in rows]


@app.get("/api/groceries/today")
def list_today_checked():
    with database.get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM grocery_items
            WHERE is_checked = 1
              AND checked_at IS NOT NULL
              AND date(checked_at) = date('now', 'localtime')
            ORDER BY checked_at ASC, id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/groceries", status_code=201)
def add_grocery(item: GroceryCreate):
    name = item.item_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Item name is required")
    with database.get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO grocery_items (item_name, category, store, aisle, quantity) VALUES (?, ?, ?, ?, ?)",
            (
                name,
                item.category.strip() or "Pantry",
                item.store.strip() or "Woolworths",
                normalize_aisle(item.aisle),
                item.quantity.strip() or "1",
            ),
        )
        conn.commit()
        created = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(created)


@app.put("/api/groceries/{item_id}")
def update_grocery(item_id: int, item: GroceryUpdate):
    name = item.item_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Item name is required")
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        conn.execute(
            "UPDATE grocery_items SET item_name = ?, category = ?, store = ?, aisle = ?, quantity = ? WHERE id = ?",
            (
                name,
                item.category.strip() or "Pantry",
                item.store.strip() or "Woolworths",
                normalize_aisle(item.aisle),
                item.quantity.strip() or "1",
                item_id,
            ),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


@app.patch("/api/groceries/{item_id}/aisle")
def update_grocery_aisle(item_id: int, payload: AisleUpdate):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        conn.execute(
            "UPDATE grocery_items SET aisle = ? WHERE id = ?",
            (normalize_aisle(payload.aisle), item_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


@app.patch("/api/groceries/{item_id}/toggle")
def toggle_grocery(item_id: int):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        if existing["is_checked"] == 0:
            conn.execute(
                "UPDATE grocery_items SET is_checked = 1, checked_at = datetime('now', 'localtime') WHERE id = ?",
                (item_id,),
            )
        else:
            conn.execute(
                "UPDATE grocery_items SET is_checked = 0, in_pantry = 0, checked_at = NULL WHERE id = ?",
                (item_id,),
            )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


@app.patch("/api/groceries/{item_id}/pantry")
def toggle_grocery_pantry(item_id: int):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        new_val = 0 if existing["in_pantry"] else 1
        conn.execute(
            "UPDATE grocery_items SET in_pantry = ? WHERE id = ?",
            (new_val, item_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


@app.delete("/api/groceries/{item_id}")
def delete_grocery(item_id: int):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        remove_upload_file(existing["image_path"])
        conn.execute("DELETE FROM grocery_items WHERE id = ?", (item_id,))
        conn.commit()
        return {"deleted": item_id}


@app.post("/api/groceries/{item_id}/image")
async def upload_grocery_image(item_id: int, file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail="Only JPG, PNG, WEBP, or GIF images are allowed")

    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")

        new_filename = f"item_{item_id}_{uuid.uuid4().hex[:8]}{ext}"
        dest = UPLOAD_DIR / new_filename
        contents = await file.read()
        dest.write_bytes(contents)

        remove_upload_file(existing["image_path"])
        rel_path = f"/static/uploads/{new_filename}"
        conn.execute(
            "UPDATE grocery_items SET image_path = ? WHERE id = ?", (rel_path, item_id)
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


@app.delete("/api/groceries/{item_id}/image")
def delete_grocery_image(item_id: int):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        remove_upload_file(existing["image_path"])
        conn.execute("UPDATE grocery_items SET image_path = NULL WHERE id = ?", (item_id,))
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


# --- LIVE DRAGON TOUCH (eCalendar) CHORES API ---
@app.get("/api/ecalendar/tasks")
def get_ecalendar_tasks(date: Optional[str] = None):
    try:
        return ecalendar.fetch_tasks(date)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/ecalendar/complete")
def complete_ecalendar_task(payload: ECalendarCompleteRequest):
    try:
        return ecalendar.complete_task(payload.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


class ECalendarTaskCreate(BaseModel):
    title: str
    description: str = ""
    frequency: str = "daily"
    stars: int = 1
    member_id: Optional[str] = None
    start_date: Optional[str] = None
    task_mode: int = 0
    routine_period: Optional[int] = None


@app.post("/api/ecalendar/tasks", status_code=201)
def create_ecalendar_task(payload: ECalendarTaskCreate):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    try:
        event_id = ecalendar.create_task(
            title=payload.title,
            description=payload.description,
            frequency=payload.frequency,
            stars=payload.stars,
            member_id=payload.member_id,
            start_date=payload.start_date,
            task_mode=payload.task_mode,
            routine_period=payload.routine_period,
        )
        return {"ok": True, "eventId": event_id}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ECalendarTaskEdit(BaseModel):
    title: str
    description: str = ""
    frequency: str = "daily"
    stars: int = 1
    member_id: Optional[str] = None
    start_date: Optional[str] = None
    task_mode: int = 0
    routine_period: Optional[int] = None
    routine_source_event_id: Optional[str] = None
    routine_instance_date: Optional[str] = None
    version: int = 1
    update_method: int = 1


@app.put("/api/ecalendar/tasks/{event_id}")
def edit_ecalendar_task(event_id: str, payload: ECalendarTaskEdit):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    try:
        return ecalendar.edit_task(
            event_id=event_id,
            title=payload.title,
            description=payload.description,
            frequency=payload.frequency,
            stars=payload.stars,
            member_id=payload.member_id,
            start_date=payload.start_date,
            task_mode=payload.task_mode,
            routine_period=payload.routine_period,
            routine_source_event_id=payload.routine_source_event_id,
            routine_instance_date=payload.routine_instance_date,
            version=payload.version,
            update_method=payload.update_method,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/ecalendar/tasks/{event_id}")
def delete_ecalendar_task(
    event_id: str,
    delete_method: int = 2,
    task_mode: int = 0,
    routine_source_event_id: Optional[str] = None,
    routine_instance_date: Optional[str] = None,
    version: int = 1,
):
    try:
        return ecalendar.delete_task(
            event_id,
            delete_method=delete_method,
            task_mode=task_mode,
            routine_source_event_id=routine_source_event_id,
            routine_instance_date=routine_instance_date,
            version=version,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- LIVE DRAGON TOUCH MEALS & RECIPES API ---
@app.get("/api/meals/categories")
def get_meal_categories():
    try:
        return ecalendar.fetch_meal_categories()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/meals/plans")
def get_meal_plans(start_date: Optional[str] = None, end_date: Optional[str] = None):
    try:
        return ecalendar.fetch_meal_plans(start_date, end_date)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/meals/plans", status_code=201)
def create_meal_plan(payload: MealPlanCreate):
    if not payload.recipeName.strip():
        raise HTTPException(status_code=400, detail="Meal name is required")
    try:
        return ecalendar.add_meal_plan(
            date_str=payload.date,
            recipe_name=payload.recipeName,
            meal_category_id=payload.mealCategoryId,
            meal_recipe_id=payload.mealRecipeId,
            meal_remark=payload.mealRemark,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.delete("/api/meals/plans/{meal_plan_id}")
def remove_meal_plan(meal_plan_id: str):
    try:
        return ecalendar.delete_meal_plan(meal_plan_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/meals/shopping-preview")
def preview_weekly_shopping(start_date: Optional[str] = None, end_date: Optional[str] = None):
    try:
        plans = ecalendar.fetch_meal_plans(start_date, end_date)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    with database.get_connection() as conn:
        groceries = [dict(r) for r in conn.execute("SELECT * FROM grocery_items").fetchall()]

    recipe_cache: Dict[str, Any] = {}
    meals_summary: List[Dict[str, Any]] = []
    items_by_key: Dict[str, Dict[str, Any]] = {}

    for p in plans:
        meal_name = (p.get("recipeName") or "Untitled Meal").strip()
        rid = p.get("mealRecipeId")
        ing_count = 0

        if rid:
            rid_str = str(rid)
            if rid_str not in recipe_cache:
                try:
                    recipe_cache[rid_str] = ecalendar.fetch_recipe_detail(rid_str) or {}
                except Exception:
                    recipe_cache[rid_str] = {}
            detail = recipe_cache[rid_str]
            raw_ings = detail.get("ingredients") or []
            for ing in raw_ings:
                text = _format_ingredient_text(ing)
                if not text:
                    continue
                ing_count += 1
                key = text.lower()
                if key not in items_by_key:
                    matched = _match_grocery_item(text, groceries)
                    if matched and matched.get("in_pantry") == 1:
                        status = "in_pantry"
                    elif matched and matched.get("is_checked") == 0:
                        status = "already_on_list"
                    else:
                        status = "need_to_buy"
                    items_by_key[key] = {
                        "ingredient": text,
                        "meals": [meal_name],
                        "status": status,
                        "matched_grocery_id": matched["id"] if matched else None,
                        "matched_grocery_name": matched["item_name"] if matched else None,
                    }
                else:
                    if meal_name not in items_by_key[key]["meals"]:
                        items_by_key[key]["meals"].append(meal_name)

        meals_summary.append({
            "date": (p.get("mealDateTime") or "")[:10],
            "mealName": meal_name,
            "hasRecipe": bool(rid),
            "ingredientCount": ing_count,
        })

    return {
        "meals": meals_summary,
        "items": list(items_by_key.values()),
    }


@app.post("/api/meals/shopping-add")
def add_weekly_shopping(payload: ShoppingAddRequest):
    added = 0
    reactivated = 0
    with database.get_connection() as conn:
        for entry in payload.items:
            name = entry.item_name.strip()
            if not name:
                continue
            if entry.matched_grocery_id:
                existing = conn.execute(
                    "SELECT * FROM grocery_items WHERE id = ?",
                    (entry.matched_grocery_id,),
                ).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE grocery_items SET is_checked = 0, in_pantry = 0, checked_at = NULL WHERE id = ?",
                        (entry.matched_grocery_id,),
                    )
                    reactivated += 1
                    continue
            conn.execute(
                "INSERT INTO grocery_items (item_name, category, store, quantity, is_checked, in_pantry) VALUES (?, 'Pantry', 'Woolworths', '1', 0, 0)",
                (name,),
            )
            added += 1
        conn.commit()
    return {"added": added, "reactivated": reactivated}


@app.get("/api/recipes")
def get_recipes():
    try:
        return ecalendar.fetch_recipes()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/recipes/{meal_recipe_id}")
def get_recipe_detail(meal_recipe_id: str):
    try:
        return ecalendar.fetch_recipe_detail(meal_recipe_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/recipes", status_code=201)
def create_or_update_recipe(payload: RecipeSave):
    if not payload.recipeName.strip():
        raise HTTPException(status_code=400, detail="Recipe name is required")
    try:
        return ecalendar.save_recipe(
            recipe_name=payload.recipeName,
            recipe_desc=payload.recipeDesc,
            servings=payload.servings,
            ingredients=payload.ingredients,
            steps=payload.steps,
            meal_recipe_id=payload.mealRecipeId,
            version=payload.version,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.delete("/api/recipes/{meal_recipe_id}")
def remove_recipe(meal_recipe_id: str):
    try:
        return ecalendar.delete_recipe(meal_recipe_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


# --- LIVE DRAGON TOUCH REWARDS & STARS API ---
@app.get("/api/calendar/events")
def get_calendar_events(start_date: Optional[str] = None, end_date: Optional[str] = None):
    try:
        return ecalendar.fetch_calendar_events(start_date=start_date, end_date=end_date)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class CalendarEventPayload(BaseModel):
    title: str
    date: str
    start_time: str = "09:00"
    end_time: str = "10:00"
    is_all_day: bool = False
    description: str = ""
    address: str = ""
    member_ids: Optional[List[str]] = None
    frequency: str = "once"
    update_method: int = 1
    origin_event_id: Optional[str] = None
    origin_start_datetime: Optional[str] = None
    origin_end_datetime: Optional[str] = None


@app.post("/api/calendar/events")
def create_calendar_event(payload: CalendarEventPayload):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    try:
        return ecalendar.create_calendar_event(
            title=payload.title,
            date=payload.date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            is_all_day=payload.is_all_day,
            description=payload.description,
            address=payload.address,
            member_ids=payload.member_ids,
            frequency=payload.frequency,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/calendar/events/{event_id}")
def edit_calendar_event(event_id: str, payload: CalendarEventPayload):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    try:
        return ecalendar.edit_calendar_event(
            event_id=event_id,
            title=payload.title,
            date=payload.date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            is_all_day=payload.is_all_day,
            description=payload.description,
            address=payload.address,
            member_ids=payload.member_ids,
            frequency=payload.frequency,
            update_method=payload.update_method,
            origin_event_id=payload.origin_event_id,
            origin_start_datetime=payload.origin_start_datetime,
            origin_end_datetime=payload.origin_end_datetime,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/calendar/events/{event_id}")
def delete_calendar_event(
    event_id: str,
    delete_method: int = 1,
    origin_event_id: Optional[str] = None,
    origin_start_datetime: Optional[str] = None,
    origin_end_datetime: Optional[str] = None,
):
    try:
        return ecalendar.delete_calendar_event(
            event_id=event_id,
            delete_method=delete_method,
            origin_event_id=origin_event_id,
            origin_start_datetime=origin_start_datetime,
            origin_end_datetime=origin_end_datetime,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/rewards")
def get_rewards():
    try:
        return ecalendar.fetch_rewards()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/rewards", status_code=201)
def create_reward(payload: RewardSaveRequest):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Reward title is required")
    if not payload.memberIds:
        raise HTTPException(status_code=400, detail="At least one family member is required")
    try:
        return ecalendar.add_reward(
            title=payload.title,
            exchange_quantity=payload.exchangeQuantity,
            member_ids=payload.memberIds,
            description=payload.description,
            emoji=payload.emoji,
            is_repeatable=payload.isRepeatable,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.put("/api/rewards/{reward_id}")
def edit_reward(reward_id: str, payload: RewardSaveRequest):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Reward title is required")
    if not payload.memberIds:
        raise HTTPException(status_code=400, detail="At least one family member is required")
    try:
        return ecalendar.update_reward(
            reward_id=reward_id,
            title=payload.title,
            exchange_quantity=payload.exchangeQuantity,
            member_ids=payload.memberIds,
            description=payload.description,
            emoji=payload.emoji or "",
            is_repeatable=payload.isRepeatable,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.delete("/api/rewards/{reward_id}")
def remove_reward(reward_id: str):
    try:
        return ecalendar.delete_reward(reward_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/rewards/{reward_id}/redeem")
def exchange_reward(reward_id: str):
    try:
        return ecalendar.redeem_reward(reward_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/rewards/give")
def give_member_stars(payload: StarGiveRequest):
    if not payload.memberIds:
        raise HTTPException(status_code=400, detail="At least one family member is required")
    if payload.starCount == 0:
        raise HTTPException(status_code=400, detail="starCount must be non-zero")
    try:
        return ecalendar.give_stars(
            member_ids=payload.memberIds,
            star_count=payload.starCount,
            remark=payload.remark,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/rewards/history/{member_id}")
def get_star_history(member_id: str, page_size: int = 20, page_num: int = 1):
    try:
        return ecalendar.fetch_star_history(
            member_id=member_id,
            page_size=page_size,
            page_num=page_num,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


# --- CLEANING PLANNER BLUEPRINT API ---
def _ensure_cleaning_defer_col(conn):
    cols = [r[1] for r in conn.execute("PRAGMA table_info(cleaning_blueprint)").fetchall()]
    if "deferred_until" not in cols:
        conn.execute("ALTER TABLE cleaning_blueprint ADD COLUMN deferred_until TEXT DEFAULT NULL")
        conn.commit()


@app.post("/api/cleaning/defer-today")
def defer_todays_cleaning():
    now_local = ecalendar._brisbane_now()
    today_str = now_local.strftime("%Y-%m-%d")
    tomorrow_str = (now_local + timedelta(days=1)).strftime("%Y-%m-%d")

    conn = sqlite3.connect("dragon.db")
    try:
        _ensure_cleaning_defer_col(conn)
        cur = conn.execute(
            """
            UPDATE cleaning_blueprint
            SET deferred_until = ?
            WHERE is_active = 1
              AND (deferred_until IS NULL OR deferred_until <= ?)
            """,
            (tomorrow_str, today_str),
        )
        conn.commit()
        return {
            "deferred_count": cur.rowcount,
            "deferred_until": tomorrow_str,
        }
    finally:
        conn.close()


@app.post("/api/cleaning/clear-defer")
def clear_cleaning_defer():
    conn = sqlite3.connect("dragon.db")
    try:
        _ensure_cleaning_defer_col(conn)
        cur = conn.execute(
            "UPDATE cleaning_blueprint SET deferred_until = NULL WHERE deferred_until IS NOT NULL"
        )
        conn.commit()
        return {"cleared_count": cur.rowcount}
    finally:
        conn.close()


@app.get("/api/cleaning")
def list_cleaning_tasks():
    with database.get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM cleaning_blueprint
            ORDER BY room COLLATE NOCASE ASC,
                     parent_task COLLATE NOCASE ASC,
                     sort_order ASC,
                     id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/cleaning", status_code=201)
def create_cleaning_task(payload: CleaningTaskCreate):
    room = payload.room.strip()
    title = payload.title.strip()
    if not room or not title:
        raise HTTPException(status_code=400, detail="Room and task title are required")
    with database.get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO cleaning_blueprint
                (room, parent_task, title, frequency, stars, assigned_member_id, is_active, sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                room,
                payload.parent_task.strip(),
                title,
                payload.frequency.strip().lower() or "weekly",
                max(0, int(payload.stars)),
                payload.assigned_member_id,
                1 if payload.is_active else 0,
                int(payload.sort_order or 0),
            ),
        )
        conn.commit()
        created = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(created)


@app.post("/api/cleaning/bulk", status_code=201)
def bulk_import_cleaning_tasks(payload: CleaningBulkImport):
    inserted = 0
    skipped = 0
    with database.get_connection() as conn:
        existing = {
            (r["room"].strip().lower(), (r["parent_task"] or "").strip().lower(), r["title"].strip().lower())
            for r in conn.execute("SELECT room, parent_task, title FROM cleaning_blueprint").fetchall()
        }
        for idx, item in enumerate(payload.tasks):
            room = item.room.strip()
            parent_task = item.parent_task.strip()
            title = item.title.strip()
            if not room or not title:
                continue
            key = (room.lower(), parent_task.lower(), title.lower())
            if key in existing:
                skipped += 1
                continue
            conn.execute(
                """
                INSERT INTO cleaning_blueprint
                    (room, parent_task, title, frequency, stars, assigned_member_id, is_active, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    room,
                    parent_task,
                    title,
                    item.frequency.strip().lower() or "weekly",
                    max(0, int(item.stars)),
                    item.assigned_member_id,
                    1 if item.is_active else 0,
                    int(item.sort_order or idx),
                ),
            )
            existing.add(key)
            inserted += 1
        conn.commit()
    return {"inserted": inserted, "skipped": skipped}


@app.put("/api/cleaning/{task_id}")
def update_cleaning_task(task_id: int, payload: CleaningTaskUpdate):
    room = payload.room.strip()
    title = payload.title.strip()
    if not room or not title:
        raise HTTPException(status_code=400, detail="Room and task title are required")
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Cleaning task not found")
        conn.execute(
            """
            UPDATE cleaning_blueprint
            SET room = ?, parent_task = ?, title = ?, frequency = ?,
                stars = ?, assigned_member_id = ?, is_active = ?, sort_order = ?
            WHERE id = ?
            """,
            (
                room,
                payload.parent_task.strip(),
                title,
                payload.frequency.strip().lower() or "weekly",
                max(0, int(payload.stars)),
                payload.assigned_member_id,
                1 if payload.is_active else 0,
                int(payload.sort_order or 0),
                task_id,
            ),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        return dict(updated)


@app.patch("/api/cleaning/{task_id}/toggle")
def toggle_cleaning_task(task_id: int):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Cleaning task not found")
        new_val = 0 if existing["is_active"] else 1
        conn.execute(
            "UPDATE cleaning_blueprint SET is_active = ? WHERE id = ?",
            (new_val, task_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        return dict(updated)


@app.post("/api/cleaning/{task_id}/push")
def push_cleaning_task(task_id: int, payload: Optional[CleaningPushRequest] = None):
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Cleaning task not found")
        if row["ecalendar_event_id"]:
            raise HTTPException(status_code=400, detail="Chore is already synced to Dragon Touch")

        member_id = (payload.member_id if payload and payload.member_id else row["assigned_member_id"]) or None
        start_date = payload.start_date if payload else None
        desc = f"{row['room']} - {row['parent_task']}" if row["parent_task"] else row["room"]

        try:
            event_id = ecalendar.create_task(
                title=row["title"],
                description=desc,
                frequency=row["frequency"],
                stars=row["stars"],
                member_id=member_id,
                start_date=start_date,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

        conn.execute(
            "UPDATE cleaning_blueprint SET ecalendar_event_id = ?, assigned_member_id = ? WHERE id = ?",
            (event_id, member_id, task_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        return dict(updated)


@app.post("/api/cleaning/{task_id}/unsync")
def unsync_cleaning_task(task_id: int):
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Cleaning task not found")

        event_id = row["ecalendar_event_id"]
        if event_id:
            try:
                ecalendar.delete_task(event_id)
            except Exception as exc:
                raise HTTPException(status_code=502, detail=str(exc))

        conn.execute(
            "UPDATE cleaning_blueprint SET ecalendar_event_id = NULL WHERE id = ?",
            (task_id,),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        return dict(updated)


@app.delete("/api/cleaning/{task_id}")
def delete_cleaning_task(task_id: int):
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM cleaning_blueprint WHERE id = ?", (task_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Cleaning task not found")
        if row["ecalendar_event_id"]:
            try:
                ecalendar.delete_task(row["ecalendar_event_id"])
            except Exception:
                pass
        conn.execute("DELETE FROM cleaning_blueprint WHERE id = ?", (task_id,))
        conn.commit()
        return {"deleted": task_id}


# --- LOCAL CHORES & TARGET REPORTS API ---
@app.get("/api/chores/overview")
def chores_overview(days: int = 7):
    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=days)
    start_str = start_dt.strftime("%Y-%m-%d %H:%M:%S")
    end_str = end_dt.strftime("%Y-%m-%d %H:%M:%S")

    with database.get_connection() as conn:
        users = [dict(u) for u in conn.execute("SELECT * FROM users ORDER BY name").fetchall()]
        chores = [dict(c) for c in conn.execute("SELECT * FROM chores ORDER BY title").fetchall()]

    summaries = []
    for u in users:
        rep = database.get_user_performance_report(u["id"], start_str, end_str)
        target = rep["weekly_target_points"] or 1
        pct = round((rep["total_points"] / target) * 100, 1)
        rep["target_pct"] = pct
        rep["target_met"] = rep["total_points"] >= rep["weekly_target_points"]
        summaries.append(rep)

    return {"days": days, "users": summaries, "chores": chores}


@app.post("/api/chores", status_code=201)
def create_chore(payload: ChoreCreate):
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Chore title is required")
    with database.get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO chores (title, points, frequency) VALUES (?, ?, ?)",
            (title, payload.points, payload.frequency.strip() or "daily"),
        )
        conn.commit()
        created = conn.execute("SELECT * FROM chores WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(created)


@app.delete("/api/chores/{chore_id}")
def delete_chore(chore_id: int):
    with database.get_connection() as conn:
        cur = conn.execute("DELETE FROM chores WHERE id = ?", (chore_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Chore not found")
        return {"deleted": chore_id}


@app.post("/api/chores/log", status_code=201)
def log_chore(payload: ChoreLogCreate):
    with database.get_connection() as conn:
        chore = conn.execute(
            "SELECT * FROM chores WHERE id = ?", (payload.chore_id,)
        ).fetchone()
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?", (payload.user_id,)
        ).fetchone()
        if not chore or not user:
            raise HTTPException(status_code=404, detail="Chore or user not found")

        points = payload.points_earned if payload.points_earned is not None else chore["points"]
        cur = conn.execute(
            "INSERT INTO chore_logs (chore_id, user_id, points_earned) VALUES (?, ?, ?)",
            (payload.chore_id, payload.user_id, points),
        )
        conn.commit()
        return {"id": cur.lastrowid, "user": user["name"], "chore": chore["title"], "points_earned": points}


@app.get("/api/reports/users/{user_id}/pdf")
def download_user_report_pdf(user_id: int, days: int = 7):
    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=days)
    rep = database.get_user_performance_report(
        user_id,
        start_dt.strftime("%Y-%m-%d %H:%M:%S"),
        end_dt.strftime("%Y-%m-%d %H:%M:%S"),
    )
    if not rep:
        raise HTTPException(status_code=404, detail="User not found")

    target = rep["weekly_target_points"] or 1
    pct = round((rep["total_points"] / target) * 100, 1)
    remaining = max(0, rep["weekly_target_points"] - rep["total_points"])

    buf = BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(72, 740, f"Dragon Hub Chore & Target Report - {rep['name']}")

    pdf.setFont("Helvetica", 11)
    pdf.drawString(72, 712, f"Window: Last {days} days (through {end_dt.strftime('%Y-%m-%d %H:%M')})")
    pdf.drawString(72, 686, f"Chores Completed: {rep['completed_count']}")
    pdf.drawString(72, 666, f"Points Earned: {rep['total_points']} / {rep['weekly_target_points']} ({pct}%)")
    pdf.drawString(72, 646, f"Points Remaining to Target: {remaining}")
    pdf.drawString(72, 620, f"Target Status: {'MET' if rep['total_points'] >= rep['weekly_target_points'] else 'IN PROGRESS'}")

    pdf.showPage()
    pdf.save()
    buf.seek(0)

    filename = f"dragon_report_{rep['name'].lower()}_{days}d.pdf"
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


# =========================================================================
# Dragon Touch Lists API
# =========================================================================
class ListPayload(BaseModel):
    listName: str
    listColor: str = "#4DBAFD"
    listLogo: str = "SUN WITH FACE"


class ListItemCreate(BaseModel):
    title: str


class ListItemUpdate(BaseModel):
    title: str
    content: str = ""


class ListItemCompletion(BaseModel):
    isCompleted: bool


@app.get("/api/lists")
def api_get_lists(include_grocery: bool = False):
    try:
        lists = ecalendar.fetch_lists()
        if not include_grocery:
            lists = [lst for lst in lists if not lst["isGrocery"]]
        return {"lists": lists}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/lists", status_code=201)
def api_create_list(payload: ListPayload):
    if not payload.listName.strip():
        raise HTTPException(status_code=400, detail="List name is required")
    try:
        return ecalendar.create_list(payload.listName, payload.listColor, payload.listLogo)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/lists/{list_id}")
def api_edit_list(list_id: str, payload: ListPayload):
    if not payload.listName.strip():
        raise HTTPException(status_code=400, detail="List name is required")
    try:
        return ecalendar.edit_list(list_id, payload.listName, payload.listColor, payload.listLogo)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/lists/{list_id}")
def api_delete_list(list_id: str):
    try:
        return ecalendar.delete_list(list_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/lists/{list_id}/items")
def api_get_list_items(list_id: str):
    try:
        return {"items": ecalendar.fetch_list_items(list_id)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/lists/{list_id}/items", status_code=201)
def api_add_list_item(list_id: str, payload: ListItemCreate):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Item title is required")
    try:
        return ecalendar.add_list_item(list_id, payload.title)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/lists/items/{item_id}")
def api_edit_list_item(item_id: str, payload: ListItemUpdate):
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Item title is required")
    try:
        return ecalendar.edit_list_item(item_id, payload.title, payload.content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/lists/items/{item_id}/completion")
def api_toggle_list_item(item_id: str, payload: ListItemCompletion):
    try:
        return ecalendar.toggle_list_item_completion(item_id, payload.isCompleted)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/lists/items/{item_id}")
def api_delete_list_item(item_id: str):
    try:
        return ecalendar.delete_list_items([item_id])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
