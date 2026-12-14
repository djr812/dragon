import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

API_BASE = "https://api.cd.myecalendar.com"
DEFAULT_DEVICE_ID = "2073209313798471681"
DEFAULT_CATEGORY_IDS = [
    "2073209315899817986",
    "2073609089698316289",
    "2073695641271787521",
    "2087660550443618306",
]


def _get_headers() -> Dict[str, str]:
    key = os.getenv("ECALENDAR_KEY", "").strip()
    token = os.getenv("ECALENDAR_TOKEN", "").strip()
    if not key or not token:
        raise RuntimeError("ECALENDAR_KEY and ECALENDAR_TOKEN must be set in .env")
    return {
        "user-agent": "Dart/3.12 (dart:io)",
        "x-zone-id": "Australia/Brisbane",
        "x-time-zone": "Australia/Brisbane",
        "x-client-capabilities": "routine-v1",
        "time-format": "12",
        "resource": "app",
        "x-language": "en",
        "versionname": "620",
        "content-type": "application/json",
        "key": key,
        "authorization": f"Bearer {token}",
    }


def _get_device_id() -> str:
    return os.getenv("ECALENDAR_DEVICE_ID", DEFAULT_DEVICE_ID).strip() or DEFAULT_DEVICE_ID


def _get_category_ids() -> List[str]:
    raw = os.getenv("ECALENDAR_CATEGORY_IDS", "").strip()
    if raw:
        return [x.strip() for x in raw.split(",") if x.strip()]
    return DEFAULT_CATEGORY_IDS


def _brisbane_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=10)


def fetch_tasks(date_str: Optional[str] = None) -> Dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    if date_str:
        target_local = datetime.strptime(date_str, "%Y-%m-%d")
    else:
        target_local = _brisbane_now()
        date_str = target_local.strftime("%Y-%m-%d")

    end_of_day_utc = (
        target_local.replace(hour=23, minute=59, second=59, microsecond=0)
        - timedelta(hours=10)
    )

    payload = {
        "isFrontHandleHidden": 1,
        "dateTime": end_of_day_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "language": "en",
        "pageSize": 1000,
        "filterOverdueMiscellaneous": 0,
        "userCalendarCategoryIds": _get_category_ids(),
        "deviceId": _get_device_id(),
        "zone": 10,
        "appCurrentTime": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "use12HourFormat": True,
    }

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/task/list", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"eCalendar API error (code {body.get('code')})")

    data = body.get("data") or {}
    raw_events = (data.get("miscEventList") or []) + (data.get("anyTimeMiscEventList") or [])

    tasks: List[Dict[str, Any]] = []
    members: Dict[str, Dict[str, Any]] = {}

    for ev in raw_events:
        cats = ev.get("userCalendarCategorys") or []
        member_list = []
        for c in cats:
            cid = str(c.get("userCalendarCategoryId") or "")
            cname = c.get("categoryName") or "Unknown"
            ccolor = c.get("categoryColor") or "#60a5fa"
            member_list.append({"id": cid, "name": cname, "color": ccolor})
            if cid and cid not in members:
                members[cid] = {
                    "id": cid,
                    "name": cname,
                    "color": ccolor,
                    "completed": 0,
                    "total": 0,
                    "stars_earned": 0,
                    "stars_total": 0,
                }

        stars = int(ev.get("starCount") or 0)
        is_done = int(ev.get("completedStatus") or 0) == 1

        for m in member_list:
            mid = m["id"]
            if mid in members:
                members[mid]["total"] += 1
                members[mid]["stars_total"] += stars
                if is_done:
                    members[mid]["completed"] += 1
                    members[mid]["stars_earned"] += stars

        rec = ev.get("eventRecurrenceRule") or {}
        tasks.append({
            "eventId": str(ev.get("eventId") or ""),
            "title": (ev.get("title") or "").strip(),
            "description": (ev.get("description") or "").strip(),
            "taskMode": int(ev.get("taskMode") or 0),
            "routineSourceEventId": ev.get("routineSourceEventId"),
            "routineInstanceDate": ev.get("routineInstanceDate") or date_str,
            "routinePeriod": ev.get("routinePeriod"),
            "startDatetime": ev.get("startDatetime"),
            "dateDescription": ev.get("dateDescription") or "",
            "recurrence": rec.get("recurrenceRuleDescription") or "",
            "isAnyTime": bool(ev.get("isAnyTime")),
            "completedStatus": 1 if is_done else 0,
            "starCount": stars,
            "version": int(ev.get("version") or 0),
            "members": member_list,
            "primaryMemberId": member_list[0]["id"] if member_list else "",
            "taskTimeoutPenaltyStarPercent": str(ev.get("taskTimeoutPenaltyStarPercent") or "0"),
            "taskTimeoutPenaltyStarCount": str(ev.get("taskTimeoutPenaltyStarCount") or "0"),
            "taskTimeoutStatus": str(ev.get("taskTimeoutStatus") or "0"),
        })

    return {
        "date": date_str,
        "members": list(members.values()),
        "tasks": tasks,
    }


def complete_task(payload: Dict[str, Any]) -> Dict[str, Any]:
    task_mode = int(payload.get("taskMode") or 0)
    target_status = int(payload.get("targetCompletedStatus") or 0)
    member_id = str(payload.get("completeUserCalendarCategoryId") or "")

    if task_mode == 1 and payload.get("routineSourceEventId"):
        req_body: Dict[str, Any] = {
            "routineSourceEventId": int(payload["routineSourceEventId"]),
            "routineInstanceDate": payload.get("routineInstanceDate"),
            "version": int(payload.get("version") or 0),
            "routinePeriod": int(payload.get("routinePeriod") or 1),
            "targetCompletedStatus": target_status,
            "completeUserCalendarCategoryId": member_id,
            "taskTimeoutPenaltyStarPercent": str(payload.get("taskTimeoutPenaltyStarPercent") or "0"),
            "taskTimeoutPenaltyStarCount": str(payload.get("taskTimeoutPenaltyStarCount") or "0"),
            "taskTimeoutStatus": str(payload.get("taskTimeoutStatus") or "0"),
        }
    else:
        event_id = str(payload.get("eventId") or "")
        start_dt = (payload.get("startDatetime") or "").strip()
        start_date, start_time = (start_dt.split(" ", 1) + [""])[:2]
        req_body = {
            "eventId": event_id,
            "originEventId": event_id,
            "startDate": start_date,
            "startTime": start_time,
            "startDatetime": start_dt,
            "originStartDatetime": start_dt,
            "version": int(payload.get("version") or 0),
            "targetCompletedStatus": target_status,
            "completeUserCalendarCategoryId": member_id,
            "taskTimeoutPenaltyStarPercent": str(payload.get("taskTimeoutPenaltyStarPercent") or "0"),
            "taskTimeoutPenaltyStarCount": str(payload.get("taskTimeoutPenaltyStarCount") or "0"),
            "taskTimeoutStatus": str(payload.get("taskTimeoutStatus") or "0"),
        }

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/task/complete", headers=_get_headers(), json=req_body)
        res.raise_for_status()
        body = res.json()

    resp_data = body.get("data") or {}
    print(
        f"[ecalendar] complete mode={task_mode} id={payload.get('eventId')} "
        f"target={target_status} -> code={body.get('code')} "
        f"status={resp_data.get('completedStatus')} ver={resp_data.get('version')}",
        flush=True,
    )

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"eCalendar complete error (code {body.get('code')})")

    return body
