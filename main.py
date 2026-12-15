import os
import secrets
import uuid
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Optional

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
                "UPDATE grocery_items SET is_checked = 0, checked_at = NULL WHERE id = ?",
                (item_id,),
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
