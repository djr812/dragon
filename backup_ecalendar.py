#!/usr/bin/env python3
"""
Read-only backup of Dragon Touch eCalendar data into:
  1. ~/dragon/backups/ecalendar_backup_YYYY-MM-DD_HHMMSS.json
  2. ~/dragon/backups/dragon_calendar_latest.ics (+ dated copy)
  3. ~/dragon/dragon.db (backup_* tables)
"""

import json
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import httpx
import ecalendar

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dragon.db"
BACKUP_DIR = BASE_DIR / "backups"
TZID = "Australia/Brisbane"

CATEGORY_NAMES = {
    "2073209315899817986": "Dave",
    "2073609089698316289": "Chrissy",
    "2073695641271787521": "Zie",
    "2073612763966660628": "Chris and Dave",
    "2087660550443618306": "Uncategorized",
}


def _dt_post(path: str, payload: Dict[str, Any]) -> Any:
    with httpx.Client(timeout=20) as client:
        res = client.post(
            f"{ecalendar.API_BASE}{path}",
            headers=ecalendar._get_headers(),
            json=payload,
        )
    res.raise_for_status()
    return res.json()


def _dt_get(path: str, params: Dict[str, Any] = None) -> Any:
    with httpx.Client(timeout=20) as client:
        res = client.get(
            f"{ecalendar.API_BASE}{path}",
            headers=ecalendar._get_headers(),
            params=params or {},
        )
    res.raise_for_status()
    return res.json()


def fetch_all_calendar_events() -> List[Dict[str, Any]]:
    """Fetch 1 year back through 2 years forward in 45-day windows (API max is 50 days)."""
    device_id = ecalendar._get_device_id()
    today = date.today()
    start = today - timedelta(days=365)
    end = today + timedelta(days=730)
    now_utc_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    all_events: Dict[str, Dict[str, Any]] = {}
    cursor = start
    while cursor <= end:
        chunk_end = min(cursor + timedelta(days=44), end)
        start_utc = datetime.combine(cursor, datetime.min.time()) - timedelta(hours=10)
        end_utc = datetime.combine(chunk_end, datetime.max.time().replace(microsecond=0)) - timedelta(hours=10)
        payload = {
            "deviceId": device_id,
            "zone": 10,
            "language": "en",
            "pageSize": 200,
            "startDatetime": start_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "endDatetime": end_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "appCurrentTime": now_utc_str,
            "use12HourFormat": True,
        }
        data = _dt_post("/app/event/list", payload)
        if data.get("code") not in (None, 200):
            raise RuntimeError(f"event/list failed ({cursor}..{chunk_end}): {data.get('msg') or data}")
        rows = data.get("rows") or (data.get("data") or {}).get("rows") or []
        for ev in rows:
            key = f"{ev.get('originEventId') or ev.get('eventId')}_{ev.get('startDatetime') or ''}"
            all_events[key] = ev
        cursor = chunk_end + timedelta(days=1)
        time.sleep(0.35)

    return list(all_events.values())


def fetch_lists_with_items() -> List[Dict[str, Any]]:
    lists = ecalendar.fetch_lists()
    for lst in lists:
        time.sleep(0.3)
        try:
            lst["items"] = ecalendar.fetch_list_items(lst["listId"])
        except Exception as exc:
            lst["items"] = []
            lst["items_error"] = str(exc)
    return lists


def fetch_chores_today() -> Any:
    device_id = ecalendar._get_device_id()
    today_str = date.today().isoformat()
    payload = {
        "deviceId": device_id,
        "date": today_str,
        "pageNum": 1,
        "pageSize": 500,
    }
    return _dt_post("/app/task/list", payload)


def fetch_meals_and_recipes() -> Dict[str, Any]:
    device_id = ecalendar._get_device_id()
    today = date.today()
    start_str = (today - timedelta(days=30)).isoformat()
    end_str = (today + timedelta(days=60)).isoformat()

    out: Dict[str, Any] = {}
    try:
        out["categories"] = _dt_get("/app/mealCategory", {"deviceId": device_id})
    except Exception as exc:
        out["categories_error"] = str(exc)
    time.sleep(0.3)

    try:
        out["plans"] = ecalendar.fetch_meal_plans(start_str, end_str)
    except Exception as exc:
        out["plans_error"] = str(exc)
    time.sleep(0.3)

    try:
        out["recipes"] = _dt_post("/app/v2/recipe/groupedList", {"deviceId": device_id, "pageSize": 1000})
    except Exception as exc:
        out["recipes_error"] = str(exc)
    return out


def fetch_rewards() -> Any:
    device_id = ecalendar._get_device_id()
    return _dt_post("/app/user/reward/category/listLite", {"deviceId": device_id})


def _ics_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _extract_category_names(ev: Dict[str, Any]) -> str:
    cats = ev.get("userCalendarCategorys") or []
    names = [c.get("categoryName") for c in cats if c.get("categoryName")]
    if names:
        return ", ".join(names)
    cat_id = str(ev.get("userCalendarCategoryId") or ev.get("categoryId") or "")
    return ev.get("categoryName") or CATEGORY_NAMES.get(cat_id, "")


def _format_ics_dt(dt_str: str, all_day: bool) -> str:
    cleaned = str(dt_str or "").strip()
    if not cleaned:
        return ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned[:19], fmt)
            if all_day:
                # Shift UTC to Brisbane (+10h) so the calendar date matches local day
                return (dt + timedelta(hours=10)).strftime("%Y%m%d")
            return dt.strftime("%Y%m%dT%H%M%SZ")
        except ValueError:
            continue
    return ""


def write_ics(events: List[Dict[str, Any]], ics_path: Path) -> int:
    now_utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Dragon Hub//eCalendar Backup//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Dragon Touch Family Calendar",
        f"X-WR-TIMEZONE:{TZID}",
    ]
    written = 0
    for ev in events:
        title = (ev.get("title") or ev.get("summary") or ev.get("eventName") or "Untitled Event").strip()
        all_day = bool(ev.get("isAllDay") or ev.get("allDay"))
        dt_start = _format_ics_dt(ev.get("startDatetime") or ev.get("startTime") or "", all_day)
        dt_end = _format_ics_dt(ev.get("endDatetime") or ev.get("endTime") or "", all_day)
        if not dt_start:
            continue

        uid_base = ev.get("originEventId") or ev.get("eventId") or f"ev-{written}"
        uid = f"{uid_base}-{dt_start}@dragon.djrogers.net.au"
        cat_name = _extract_category_names(ev)
        desc = ev.get("description") or ev.get("remark") or ev.get("note") or ""
        loc = ev.get("location") or ""

        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{uid}")
        lines.append(f"DTSTAMP:{now_utc}")
        if all_day:
            lines.append(f"DTSTART;VALUE=DATE:{dt_start}")
            if dt_end:
                lines.append(f"DTEND;VALUE=DATE:{dt_end}")
        else:
            lines.append(f"DTSTART:{dt_start}")
            if dt_end:
                lines.append(f"DTEND:{dt_end}")
        lines.append(f"SUMMARY:{_ics_escape(title)}")
        if desc:
            lines.append(f"DESCRIPTION:{_ics_escape(desc)}")
        if loc:
            lines.append(f"LOCATION:{_ics_escape(loc)}")
        if cat_name:
            lines.append(f"CATEGORIES:{_ics_escape(cat_name)}")
        lines.append("END:VEVENT")
        written += 1

    lines.append("END:VCALENDAR")
    ics_path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return written


def sync_to_sqlite(snapshot: Dict[str, Any], synced_at: str) -> None:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript("""
        CREATE TABLE IF NOT EXISTS backup_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            summary_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS backup_calendar_events (
            event_key TEXT PRIMARY KEY,
            origin_event_id TEXT,
            title TEXT,
            start_dt TEXT,
            end_dt TEXT,
            all_day INTEGER,
            category_name TEXT,
            raw_json TEXT NOT NULL,
            synced_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS backup_lists (
            list_id TEXT PRIMARY KEY,
            list_name TEXT,
            raw_json TEXT NOT NULL,
            synced_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS backup_list_items (
            item_id TEXT PRIMARY KEY,
            list_id TEXT NOT NULL,
            title TEXT,
            is_completed INTEGER,
            raw_json TEXT NOT NULL,
            synced_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS backup_blobs (
            section TEXT PRIMARY KEY,
            raw_json TEXT NOT NULL,
            synced_at TEXT NOT NULL
        );
    """)

    # Mirror Calendar Events
    for ev in snapshot.get("calendar_events", []):
        key = f"{ev.get('originEventId') or ev.get('eventId')}_{ev.get('startDatetime') or ''}"
        cat_name = _extract_category_names(ev)
        cur.execute(
            """
            INSERT INTO backup_calendar_events
                (event_key, origin_event_id, title, start_dt, end_dt, all_day, category_name, raw_json, synced_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(event_key) DO UPDATE SET
                title=excluded.title,
                start_dt=excluded.start_dt,
                end_dt=excluded.end_dt,
                all_day=excluded.all_day,
                category_name=excluded.category_name,
                raw_json=excluded.raw_json,
                synced_at=excluded.synced_at
            """,
            (
                key,
                str(ev.get("originEventId") or ev.get("eventId") or ""),
                ev.get("title") or ev.get("summary") or ev.get("eventName") or "",
                ev.get("startDatetime") or ev.get("startTime") or "",
                ev.get("endDatetime") or ev.get("endTime") or "",
                1 if (ev.get("isAllDay") or ev.get("allDay")) else 0,
                cat_name,
                json.dumps(ev, ensure_ascii=False),
                synced_at,
            ),
        )

    # Mirror Lists & Items
    for lst in snapshot.get("lists", []):
        cur.execute(
            """
            INSERT INTO backup_lists (list_id, list_name, raw_json, synced_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(list_id) DO UPDATE SET
                list_name=excluded.list_name,
                raw_json=excluded.raw_json,
                synced_at=excluded.synced_at
            """,
            (lst["listId"], lst["listName"], json.dumps(lst, ensure_ascii=False), synced_at),
        )
        for item in lst.get("items", []):
            cur.execute(
                """
                INSERT INTO backup_list_items (item_id, list_id, title, is_completed, raw_json, synced_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(item_id) DO UPDATE SET
                    list_id=excluded.list_id,
                    title=excluded.title,
                    is_completed=excluded.is_completed,
                    raw_json=excluded.raw_json,
                    synced_at=excluded.synced_at
                """,
                (
                    item["itemId"],
                    lst["listId"],
                    item["title"],
                    1 if item.get("isCompleted") else 0,
                    json.dumps(item, ensure_ascii=False),
                    synced_at,
                ),
            )

    # Mirror Chores, Meals/Recipes, Rewards as JSON blobs
    for section in ("chores", "meals_and_recipes", "rewards"):
        cur.execute(
            """
            INSERT INTO backup_blobs (section, raw_json, synced_at)
            VALUES (?, ?, ?)
            ON CONFLICT(section) DO UPDATE SET
                raw_json=excluded.raw_json,
                synced_at=excluded.synced_at
            """,
            (section, json.dumps(snapshot.get(section), ensure_ascii=False), synced_at),
        )

    cur.execute(
        "INSERT INTO backup_snapshots (created_at, summary_json) VALUES (?, ?)",
        (synced_at, json.dumps(snapshot["summary"], ensure_ascii=False)),
    )
    conn.commit()
    conn.close()


def prune_old_backups(keep_days: int = 30) -> None:
    cutoff = time.time() - (keep_days * 86400)
    for p in BACKUP_DIR.glob("ecalendar_backup_*.json"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
    for p in BACKUP_DIR.glob("dragon_calendar_20*.ics"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)


def main() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    ts = now.strftime("%Y-%m-%d_%H%M%S")
    day_str = now.strftime("%Y-%m-%d")
    synced_at = now.isoformat(timespec="seconds")

    snapshot: Dict[str, Any] = {"created_at": synced_at, "errors": {}}

    try:
        snapshot["calendar_events"] = fetch_all_calendar_events()
    except Exception as exc:
        snapshot["calendar_events"] = []
        snapshot["errors"]["calendar_events"] = str(exc)

    try:
        snapshot["lists"] = fetch_lists_with_items()
    except Exception as exc:
        snapshot["lists"] = []
        snapshot["errors"]["lists"] = str(exc)

    try:
        snapshot["chores"] = fetch_chores_today()
    except Exception as exc:
        snapshot["chores"] = {}
        snapshot["errors"]["chores"] = str(exc)

    try:
        snapshot["meals_and_recipes"] = fetch_meals_and_recipes()
    except Exception as exc:
        snapshot["meals_and_recipes"] = {}
        snapshot["errors"]["meals_and_recipes"] = str(exc)

    try:
        snapshot["rewards"] = fetch_rewards()
    except Exception as exc:
        snapshot["rewards"] = {}
        snapshot["errors"]["rewards"] = str(exc)

    total_list_items = sum(len(l.get("items", [])) for l in snapshot["lists"])
    snapshot["summary"] = {
        "calendar_events": len(snapshot["calendar_events"]),
        "lists": len(snapshot["lists"]),
        "list_items": total_list_items,
        "errors": snapshot["errors"],
    }

    json_path = BACKUP_DIR / f"ecalendar_backup_{ts}.json"
    json_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")

    ics_dated = BACKUP_DIR / f"dragon_calendar_{day_str}.ics"
    ics_latest = BACKUP_DIR / "dragon_calendar_latest.ics"
    ics_count = write_ics(snapshot["calendar_events"], ics_dated)
    ics_latest.write_text(ics_dated.read_text(encoding="utf-8"), encoding="utf-8")

    sync_to_sqlite(snapshot, synced_at)
    prune_old_backups(keep_days=30)

    print("=== Dragon Touch Backup Complete ===")
    print(f"Calendar events : {len(snapshot['calendar_events'])} (exported {ics_count} to .ics)")
    print(f"Lists           : {len(snapshot['lists'])} ({total_list_items} items)")
    print(f"JSON snapshot   : {json_path}")
    print(f"iCalendar (.ics): {ics_latest}")
    print(f"SQLite DB       : {DB_PATH}")
    if snapshot["errors"]:
        print(f"Warnings        : {snapshot['errors']}")


if __name__ == "__main__":
    main()
