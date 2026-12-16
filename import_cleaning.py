#!/usr/bin/env python3
"""Duplicate-safe CLI importer for Dragon Hub cleaning_blueprint tasks."""
import json
import sys
from pathlib import Path
import database


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 import_cleaning.py <tasks.json>")
        sys.exit(1)

    src = Path(sys.argv[1])
    raw = json.loads(src.read_text(encoding="utf-8"))
    tasks = raw["tasks"] if isinstance(raw, dict) and "tasks" in raw else raw
    if not isinstance(tasks, list):
        print("Error: JSON must be a list of tasks or {\"tasks\": [...]}")
        sys.exit(1)

    inserted = 0
    skipped = 0
    with database.get_connection() as conn:
        existing = {
            (r["room"].strip().lower(), (r["parent_task"] or "").strip().lower(), r["title"].strip().lower())
            for r in conn.execute("SELECT room, parent_task, title FROM cleaning_blueprint").fetchall()
        }
        for idx, item in enumerate(tasks):
            room = str(item.get("room", "")).strip()
            parent_task = str(item.get("parent_task", "")).strip()
            title = str(item.get("title", "")).strip()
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
                    str(item.get("frequency", "weekly")).strip().lower() or "weekly",
                    max(0, int(item.get("stars", 1))),
                    item.get("assigned_member_id"),
                    1 if item.get("is_active", 1) else 0,
                    int(item.get("sort_order", idx)),
                ),
            )
            existing.add(key)
            inserted += 1
        conn.commit()

    print(f"Done: inserted {inserted}, skipped {skipped} duplicate(s).")


if __name__ == "__main__":
    main()
