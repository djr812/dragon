from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

import database

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Dragon Hub")
database.init_db()
database.seed_defaults()

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class GroceryCreate(BaseModel):
    item_name: str
    category: str = "Pantry"
    quantity: str = "1"


class ChoreCreate(BaseModel):
    title: str
    points: int = 10
    frequency: str = "daily"


class ChoreLogCreate(BaseModel):
    chore_id: int
    user_id: int
    points_earned: Optional[int] = None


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
            "SELECT * FROM grocery_items ORDER BY is_checked ASC, category ASC, item_name ASC"
        ).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/groceries", status_code=201)
def add_grocery(item: GroceryCreate):
    name = item.item_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Item name is required")
    with database.get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO grocery_items (item_name, category, quantity) VALUES (?, ?, ?)",
            (name, item.category.strip() or "Pantry", item.quantity.strip() or "1"),
        )
        conn.commit()
        created = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(created)


@app.patch("/api/groceries/{item_id}/toggle")
def toggle_grocery(item_id: int):
    with database.get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Grocery item not found")
        new_state = 0 if existing["is_checked"] else 1
        conn.execute(
            "UPDATE grocery_items SET is_checked = ? WHERE id = ?", (new_state, item_id)
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM grocery_items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(updated)


@app.delete("/api/groceries/checked")
def clear_checked_groceries():
    with database.get_connection() as conn:
        cur = conn.execute("DELETE FROM grocery_items WHERE is_checked = 1")
        conn.commit()
        return {"deleted": cur.rowcount}


# --- CHORES & TARGET REPORTS API ---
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
