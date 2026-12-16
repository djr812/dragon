import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

API_BASE = "https://api.cd.myecalendar.com"
DEFAULT_DEVICE_ID = "2073209313798471681"
DEFAULT_MEAL_CATEGORY_ID = "2073209700160679940"
CALENDAR_CATEGORIES: List[Dict[str, str]] = [
    {"id": "2073209315899817986", "name": "Dave", "color": "#4DBAFD"},
    {"id": "2073609089698316289", "name": "Chrissy", "color": "#FF8200"},
    {"id": "2073695641271787521", "name": "Zie", "color": "#EF64C6"},
    {"id": "2073612763966660628", "name": "Chris and Dave", "color": "#17C096"},
    {"id": "2087660550443618306", "name": "Uncategorized", "color": "#E46E7A"},
]

DEFAULT_CATEGORY_IDS = [
    "2073209315899817986",
    "2073609089698316289",
    "2073695641271787521",
    "2087660550443618306",
]

FREQUENCY_RULES = {
    "daily": {"recurrenceUnit": 1, "recurrenceValue": 1},
    "weekly": {"recurrenceUnit": 2, "recurrenceValue": 1},
    "fortnightly": {"recurrenceUnit": 2, "recurrenceValue": 2},
    "monthly": {"recurrenceUnit": 3, "recurrenceValue": 1},
    "seasonal": {"recurrenceUnit": 3, "recurrenceValue": 3},
}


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


def _get_meal_category_id() -> str:
    return (
        os.getenv("ECALENDAR_MEAL_CATEGORY_ID", DEFAULT_MEAL_CATEGORY_ID).strip()
        or DEFAULT_MEAL_CATEGORY_ID
    )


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


def create_task(
    title: str,
    description: str = "",
    frequency: str = "weekly",
    stars: int = 1,
    member_id: Optional[str] = None,
    start_date: Optional[str] = None,
    task_mode: int = 0,
    routine_period: Optional[int] = None,
) -> str:
    if start_date:
        target_local = datetime.strptime(start_date, "%Y-%m-%d").replace(hour=9, minute=0, second=0, microsecond=0)
    else:
        target_local = _brisbane_now().replace(hour=9, minute=0, second=0, microsecond=0)

    date_part = target_local.strftime("%Y-%m-%d")
    start_utc = target_local - timedelta(hours=10)
    cat_ids = [str(member_id)] if member_id else [_get_category_ids()[0]]
    freq_key = (frequency or "weekly").strip().lower()
    is_routine = int(task_mode or 0) == 1
    period = int(routine_period or 1) if is_routine else None

    if is_routine:
        rule = None
        if freq_key != "once":
            base_rule = dict(FREQUENCY_RULES.get(freq_key, FREQUENCY_RULES["daily"]))
            rule = {
                "recurrenceUnit": base_rule["recurrenceUnit"],
                "recurrenceValue": str(base_rule["recurrenceValue"]),
                "weekDays": [target_local.isoweekday()] if base_rule.get("recurrenceUnit") == 2 else None,
                "recurrenceMonthOption": None,
                "eventRecurrenceRulesId": 0,
            }
        payload: Dict[str, Any] = {
            "deviceId": _get_device_id(),
            "title": title.strip(),
            "eventType": "2",
            "isRecurring": 0 if freq_key == "once" else 1,
            "userCalendarCategoryIds": cat_ids,
            "zone": 10,
            "emoji": None,
            "taskType": 0,
            "description": description.strip(),
            "taskTimeoutPenalty": 0,
            "taskTimeoutPenaltyStarPercent": "0.00",
            "taskTimeoutPenaltyStarCount": 0,
            "taskMode": 1,
            "routinePeriods": [period],
            "routineStartDate": date_part,
            "timerDurationSeconds": None,
            "starCount": str(max(0, int(stars or 0))),
            "priority": "0",
            "eventRecurrenceRule": rule,
        }
    else:
        payload = {
            "deviceId": _get_device_id(),
            "title": title.strip(),
            "description": description.strip(),
            "eventType": 2,
            "taskMode": 0,
            "isAllDay": 1,
            "isAnyTime": True,
            "startDatetime": start_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "userCalendarCategoryIds": cat_ids,
            "starCount": max(0, int(stars or 0)),
            "priority": 0,
            "addEventZone": 10,
            "taskType": 0,
            "taskTimeoutPenalty": 0,
        }
        if freq_key == "once":
            payload["isRecurring"] = 0
        else:
            rule = dict(FREQUENCY_RULES.get(freq_key, FREQUENCY_RULES["weekly"]))
            if rule.get("recurrenceUnit") == 2:
                rule["weekDays"] = [target_local.isoweekday()]
            payload["isRecurring"] = 1
            payload["eventRecurrenceRule"] = rule

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/task", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"eCalendar create task error (code {body.get('code')})")

    data = body.get("data") or {}
    event_ids = data.get("eventIds") or []
    if event_ids:
        return str(event_ids[0])
    if data.get("eventId"):
        return str(data["eventId"])
    raise RuntimeError("Dragon Touch created the task but did not return an eventId")



def delete_task(
    event_id: str,
    delete_method: int = 2,
    task_mode: int = 0,
    routine_source_event_id: Optional[str] = None,
    routine_instance_date: Optional[str] = None,
    version: int = 1,
) -> Dict[str, Any]:
    if int(task_mode or 0) == 1:
        source_id = routine_source_event_id or event_id
        payload: Dict[str, Any] = {
            "routineSourceEventId": int(source_id),
            "routineInstanceDate": routine_instance_date or _brisbane_now().strftime("%Y-%m-%d"),
            "version": int(version or 1),
            "deleteMethod": int(delete_method),
        }
    else:
        payload = {
            "eventId": str(event_id),
            "deleteMethod": int(delete_method),
        }

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/task/delete", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"eCalendar delete task error (code {body.get('code')})")
    return {"ok": True, "eventId": str(event_id)}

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


# --- MEALS & RECIPES ---

def fetch_meal_categories() -> Any:
    params = {
        "deviceId": _get_device_id(),
        "isFilterHidden": 1,
    }
    with httpx.Client(timeout=15) as client:
        res = client.get(f"{API_BASE}/app/mealCategory", headers=_get_headers(), params=params)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"mealCategory error (code {body.get('code')})")
    return body.get("data") or []


def fetch_meal_plans(start_date: Optional[str] = None, end_date: Optional[str] = None) -> Any:
    if not start_date:
        start_dt = _brisbane_now()
        start_date = start_dt.strftime("%Y-%m-%d")
    else:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")

    if not end_date:
        end_date = (start_dt + timedelta(days=6)).strftime("%Y-%m-%d")

    payload = {
        "deviceId": _get_device_id(),
        "mealCategoryId": _get_meal_category_id(),
        "startDate": start_date,
        "endDate": end_date,
        "zone": 10,
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/mealPlan/list", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"mealPlan/list error (code {body.get('code')})")
    return body.get("data") or []


def add_meal_plan(
    date_str: str,
    recipe_name: str,
    meal_category_id: Optional[str] = None,
    meal_recipe_id: Optional[str] = None,
    meal_remark: str = "",
) -> Any:
    payload: Dict[str, Any] = {
        "deviceId": _get_device_id(),
        "mealCategoryId": meal_category_id or _get_meal_category_id(),
        "mealDateTime": f"{date_str} 23:59:59",
        "recipeName": recipe_name.strip(),
        "mealRemark": meal_remark.strip(),
        "isRecurring": 0,
        "zone": 10,
        "addZone": 10,
    }
    if meal_recipe_id:
        payload["mealRecipeId"] = str(meal_recipe_id)

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/mealPlan", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"mealPlan add error (code {body.get('code')})")
    return body.get("data")


def delete_meal_plan(meal_plan_id: str, delete_method: int = 0) -> Any:
    payload = {
        "deviceId": _get_device_id(),
        "mealPlanId": str(meal_plan_id),
        "deleteMethod": delete_method,
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/mealPlan/delete", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"mealPlan delete error (code {body.get('code')})")
    return body.get("data")


def fetch_recipes() -> Any:
    payload = {
        "deviceId": _get_device_id(),
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/v2/recipe/groupedList", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"recipe/groupedList error (code {body.get('code')})")
    return body.get("data") or []


def fetch_recipe_detail(meal_recipe_id: str) -> Any:
    params = {
        "deviceId": _get_device_id(),
        "mealRecipeId": str(meal_recipe_id),
    }
    with httpx.Client(timeout=15) as client:
        res = client.get(f"{API_BASE}/app/v2/recipe/detail", headers=_get_headers(), params=params)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"recipe/detail error (code {body.get('code')})")
    return body.get("data")


def save_recipe(
    recipe_name: str,
    recipe_desc: str = "",
    servings: int = 4,
    ingredients: Optional[List[Dict[str, Any]]] = None,
    steps: Optional[List[Dict[str, Any]]] = None,
    meal_recipe_id: Optional[str] = None,
    version: Optional[int] = None,
) -> Any:
    payload: Dict[str, Any] = {
        "deviceId": _get_device_id(),
        "recipeName": recipe_name.strip(),
        "recipeDesc": recipe_desc.strip(),
        "servings": int(servings or 1),
        "sourceType": "custom",
        "ingredients": ingredients or [],
        "steps": steps or [],
    }
    if meal_recipe_id:
        payload["mealRecipeId"] = str(meal_recipe_id)
        endpoint = f"{API_BASE}/app/v2/recipe/edit"
    else:
        endpoint = f"{API_BASE}/app/v2/recipe"

    if version is not None:
        payload["version"] = int(version)

    with httpx.Client(timeout=15) as client:
        res = client.post(endpoint, headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"recipe save error (code {body.get('code')})")
    return body.get("data")


def delete_recipe(meal_recipe_id: str, delete_option: int = 0) -> Any:
    payload = {
        "deviceId": _get_device_id(),
        "mealRecipeId": str(meal_recipe_id),
        "deleteOption": delete_option,
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/v2/recipe/delete", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"recipe delete error (code {body.get('code')})")
    return body.get("data")


# --- REWARDS & LIVE STARS ---

def fetch_rewards() -> List[Dict[str, Any]]:
    payload = {
        "deviceId": _get_device_id(),
        "isFilterDinnerPlanCategory": 1,
        "pageSize": 1000,
        "pageNum": 1,
        "isShowFinished": 1,
        "sortField": "exchange_quantity",
        "sortOrder": "asc",
        "rewardType": -1,
        "language": "en",
        "userCalendarCategoryIds": _get_category_ids(),
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{API_BASE}/app/user/reward/category/listLite",
            headers=_get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"reward/listLite error (code {body.get('code')})")
    return body.get("data") or []


def add_reward(
    title: str,
    exchange_quantity: int,
    member_ids: List[str],
    description: str = "",
    emoji: Optional[str] = None,
    is_repeatable: int = 1,
) -> Any:
    payload = {
        "title": title.strip(),
        "isRepeatable": int(is_repeatable),
        "description": description.strip(),
        "emoji": emoji,
        "userCalendarCategoryIds": [str(m) for m in member_ids],
        "exchangeQuantity": str(max(1, int(exchange_quantity))),
        "rewardType": 0,
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{API_BASE}/app/user/reward/add",
            headers=_get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"reward/add error (code {body.get('code')})")
    return body.get("data")


def update_reward(
    reward_id: str,
    title: str,
    exchange_quantity: int,
    member_ids: List[str],
    description: str = "",
    emoji: str = "",
    is_repeatable: int = 1,
) -> Any:
    payload = {
        "id": str(reward_id),
        "title": title.strip(),
        "isRepeatable": int(is_repeatable),
        "description": description.strip(),
        "emoji": emoji or "",
        "userCalendarCategoryIds": [str(m) for m in member_ids],
        "exchangeQuantity": str(max(1, int(exchange_quantity))),
        "rewardType": 0,
    }
    with httpx.Client(timeout=15) as client:
        res = client.put(
            f"{API_BASE}/app/user/reward/update",
            headers=_get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"reward/update error (code {body.get('code')})")
    return body.get("data")


def give_stars(member_ids: List[str], star_count: int, remark: str = "") -> Any:
    payload = {
        "userCalendarTypeIds": [str(m) for m in member_ids],
        "starCount": int(star_count),
        "remark": remark.strip(),
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{API_BASE}/app/user/reward/give",
            headers=_get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"reward/give error (code {body.get('code')})")
    return body.get("data")


def fetch_star_history(member_id: str, page_size: int = 20, page_num: int = 1) -> Dict[str, Any]:
    params = {"pageSize": int(page_size), "pageNum": int(page_num)}
    payload = {"userCalendarCategoryId": str(member_id)}
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{API_BASE}/app/user/starRecord/page",
            headers=_get_headers(),
            params=params,
            json=payload,
        )
        res.raise_for_status()
        body = res.json()

    if isinstance(body, dict) and "rows" in body:
        return body
    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"starRecord/page error (code {body.get('code')})")
    return body.get("data") or {"total": 0, "rows": []}


def delete_reward(reward_id: str) -> Any:
    params = {"id": str(reward_id)}
    with httpx.Client(timeout=15) as client:
        res = client.delete(
            f"{API_BASE}/app/user/reward/delete",
            headers=_get_headers(),
            params=params,
        )
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"reward/delete error (code {body.get('code')})")
    return body.get("data")


def redeem_reward(reward_id: str) -> Any:
    payload = {"rewardId": str(reward_id)}
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{API_BASE}/app/user/reward/exchange",
            headers=_get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"reward/exchange error (code {body.get('code')})")
    return body.get("data")


def _utc_str_to_brisbane(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    try:
        dt = datetime.strptime(dt_str[:19], "%Y-%m-%d %H:%M:%S")
        return dt + timedelta(hours=10)
    except ValueError:
        return None


def fetch_calendar_events(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    if start_date:
        start_local = datetime.strptime(start_date, "%Y-%m-%d")
    else:
        start_local = _brisbane_now().replace(hour=0, minute=0, second=0, microsecond=0)
        start_date = start_local.strftime("%Y-%m-%d")

    if end_date:
        end_local = datetime.strptime(end_date, "%Y-%m-%d")
    else:
        end_local = start_local + timedelta(days=6)
        end_date = end_local.strftime("%Y-%m-%d")

    start_utc = start_local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=10)
    end_utc = end_local.replace(hour=23, minute=59, second=59, microsecond=0) - timedelta(hours=10)

    payload = {
        "deviceId": _get_device_id(),
        "zone": 10,
        "language": "en",
        "pageSize": 200,
        "startDatetime": start_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "endDatetime": end_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "appCurrentTime": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "use12HourFormat": True,
    }

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/event/list", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"event/list error (code {body.get('code')})")

    rows = body.get("rows") or []
    events: List[Dict[str, Any]] = []

    for ev in rows:
        is_all_day = bool(ev.get("isAllDay"))
        s_local = _utc_str_to_brisbane(ev.get("startDatetime"))
        e_local = _utc_str_to_brisbane(ev.get("endDatetime"))

        if is_all_day:
            time_label = "All day"
        elif s_local and e_local:
            time_label = f"{s_local.strftime('%H:%M')}–{e_local.strftime('%H:%M')}"
        elif s_local:
            time_label = s_local.strftime("%H:%M")
        else:
            time_label = ""

        members = []
        for c in (ev.get("userCalendarCategorys") or []):
            members.append({
                "id": str(c.get("userCalendarCategoryId") or ""),
                "name": c.get("categoryName") or "Unknown",
                "color": c.get("categoryColor") or "#60a5fa",
            })

        events.append({
            "eventId": str(ev.get("eventId") or ""),
            "title": ev.get("title") or "Untitled Event",
            "isAllDay": is_all_day,
            "date": s_local.strftime("%Y-%m-%d") if s_local else start_date,
            "startLocal": s_local.strftime("%Y-%m-%d %H:%M") if s_local else None,
            "endLocal": e_local.strftime("%Y-%m-%d %H:%M") if e_local else None,
            "timeLabel": time_label,
            "description": ev.get("description") or "",
            "address": ev.get("address") or "",
            "isRecurring": bool(ev.get("isRecurring")),
                "isGenerate": bool(ev.get("isGenerate")),
                "originEventId": str(ev.get("originEventId")) if ev.get("originEventId") else None,
                "startUtc": ev.get("startDatetime"),
                "endUtc": ev.get("endDatetime"),
            "members": members,
        })

    events.sort(key=lambda x: (x["date"], not x["isAllDay"], x["startLocal"] or ""))
    return {
        "start_date": start_date,
        "end_date": end_date,
        "count": len(events),
        "events": events,
        "categories": CALENDAR_CATEGORIES,
    }


def edit_task(
    event_id: str,
    title: str,
    description: str = "",
    frequency: str = "daily",
    stars: int = 1,
    member_id: Optional[str] = None,
    start_date: Optional[str] = None,
    task_mode: int = 0,
    routine_period: Optional[int] = None,
    routine_source_event_id: Optional[str] = None,
    routine_instance_date: Optional[str] = None,
    version: int = 1,
    update_method: int = 1,
) -> Dict[str, Any]:
    if start_date:
        target_local = datetime.strptime(start_date, "%Y-%m-%d").replace(hour=9, minute=0, second=0, microsecond=0)
    else:
        target_local = _brisbane_now().replace(hour=9, minute=0, second=0, microsecond=0)

    date_part = target_local.strftime("%Y-%m-%d")
    start_utc = target_local - timedelta(hours=10)
    cat_ids = [str(member_id)] if member_id else [_get_category_ids()[0]]
    freq_key = (frequency or "daily").strip().lower()
    is_routine = int(task_mode or 0) == 1
    period = int(routine_period or 1) if is_routine else None

    if is_routine:
        rule = None
        if freq_key != "once":
            base_rule = dict(FREQUENCY_RULES.get(freq_key, FREQUENCY_RULES["daily"]))
            rule = {
                "recurrenceUnit": base_rule["recurrenceUnit"],
                "recurrenceValue": str(base_rule["recurrenceValue"]),
                "weekDays": [target_local.isoweekday()] if base_rule.get("recurrenceUnit") == 2 else None,
                "recurrenceMonthOption": None,
            }
        source_id = routine_source_event_id or event_id
        payload: Dict[str, Any] = {
            "deviceId": _get_device_id(),
            "title": title.strip(),
            "eventType": "2",
            "isRecurring": 0 if freq_key == "once" else 1,
            "userCalendarCategoryIds": cat_ids,
            "zone": 10,
            "emoji": None,
            "taskType": 0,
            "description": description.strip(),
            "taskTimeoutPenalty": 0,
            "taskTimeoutPenaltyStarPercent": "0.00",
            "taskTimeoutPenaltyStarCount": 0,
            "taskMode": 1,
            "routinePeriods": [period],
            "timerDurationSeconds": None,
            "starCount": str(max(0, int(stars or 0))),
            "priority": "0",
            "eventRecurrenceRule": rule,
            "version": int(version or 1),
            "updateMethod": int(update_method),
            "routineSourceEventId": int(source_id),
            "routineInstanceDate": routine_instance_date or date_part,
        }
    else:
        payload = {
            "deviceId": _get_device_id(),
            "eventId": str(event_id),
            "title": title.strip(),
            "description": description.strip(),
            "eventType": 2,
            "taskMode": 0,
            "isAllDay": 1,
            "isAnyTime": True,
            "startDatetime": start_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "userCalendarCategoryIds": cat_ids,
            "starCount": max(0, int(stars or 0)),
            "priority": 0,
            "zone": 10,
            "addEventZone": 10,
            "taskType": 0,
            "taskTimeoutPenalty": 0,
            "version": int(version or 1),
            "updateMethod": int(update_method),
        }
        if freq_key == "once":
            payload["isRecurring"] = 0
        else:
            rule = dict(FREQUENCY_RULES.get(freq_key, FREQUENCY_RULES["weekly"]))
            if rule.get("recurrenceUnit") == 2:
                rule["weekDays"] = [target_local.isoweekday()]
            payload["isRecurring"] = 1
            payload["eventRecurrenceRule"] = rule

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/task/edit", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"eCalendar edit task error (code {body.get('code')})")
    return {"ok": True, "eventId": str(event_id), "data": body.get("data")}


def _build_calendar_event_payload(
    title: str,
    date: str,
    start_time: str = "09:00",
    end_time: str = "10:00",
    is_all_day: bool = False,
    description: str = "",
    address: str = "",
    member_ids: Optional[List[str]] = None,
    frequency: str = "once",
) -> Dict[str, Any]:
    if is_all_day:
        start_local = datetime.strptime(f"{date} 00:00", "%Y-%m-%d %H:%M")
        end_local = datetime.strptime(f"{date} 23:59", "%Y-%m-%d %H:%M").replace(second=59)
    else:
        start_local = datetime.strptime(f"{date} {start_time}", "%Y-%m-%d %H:%M")
        end_local = datetime.strptime(f"{date} {end_time}", "%Y-%m-%d %H:%M")
        if end_local <= start_local:
            end_local = start_local + timedelta(hours=1)

    start_utc = (start_local - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M:%S")
    end_utc = (end_local - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M:%S")
    cat_ids = [str(m) for m in (member_ids or []) if str(m).strip()] or [_get_category_ids()[0]]

    freq_key = (frequency or "once").strip().lower()
    is_recurring = 0
    rule = None
    if freq_key != "once":
        base_rule = dict(FREQUENCY_RULES.get(freq_key, FREQUENCY_RULES["weekly"]))
        is_recurring = 1
        rule = {
            "eventRecurrenceRulesId": None,
            "recurrenceValue": base_rule["recurrenceValue"],
            "recurrenceUnit": base_rule["recurrenceUnit"],
            "weekDays": [start_local.isoweekday()] if base_rule.get("recurrenceUnit") == 2 else None,
            "recurrenceMonthOption": None,
            "recurrenceEndDatetime": None,
        }

    return {
        "deviceId": _get_device_id(),
        "googleCalendarId": None,
        "title": title.strip(),
        "eventType": 0,
        "isAllDay": 1 if is_all_day else 0,
        "startDatetime": start_utc,
        "endDatetime": end_utc,
        "isRecurring": is_recurring,
        "eventRecurrenceRule": rule,
        "description": (description or "").strip(),
        "locationInfo": None,
        "weatherInfo": None,
        "currentCity": None,
        "address": (address or "").strip(),
        "userCalendarCategoryIds": cat_ids,
        "zone": 10,
        "apiVersion": "2.0",
        "timeReminders": [],
        "isAnniversary": 0,
        "isAnniversaryPinned": 0,
        "reminderPipelineVersion": 1,
    }


def create_calendar_event(
    title: str,
    date: str,
    start_time: str = "09:00",
    end_time: str = "10:00",
    is_all_day: bool = False,
    description: str = "",
    address: str = "",
    member_ids: Optional[List[str]] = None,
    frequency: str = "once",
) -> Dict[str, Any]:
    payload = _build_calendar_event_payload(
        title=title,
        date=date,
        start_time=start_time,
        end_time=end_time,
        is_all_day=is_all_day,
        description=description,
        address=address,
        member_ids=member_ids,
        frequency=frequency,
    )
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/event/add", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"event/add error (code {body.get('code')})")
    return {"ok": True, "data": body.get("data")}


def edit_calendar_event(
    event_id: str,
    title: str,
    date: str,
    start_time: str = "09:00",
    end_time: str = "10:00",
    is_all_day: bool = False,
    description: str = "",
    address: str = "",
    member_ids: Optional[List[str]] = None,
    frequency: str = "once",
    update_method: int = 1,
    origin_event_id: Optional[str] = None,
    origin_start_datetime: Optional[str] = None,
    origin_end_datetime: Optional[str] = None,
) -> Dict[str, Any]:
    payload = _build_calendar_event_payload(
        title=title,
        date=date,
        start_time=start_time,
        end_time=end_time,
        is_all_day=is_all_day,
        description=description,
        address=address,
        member_ids=member_ids,
        frequency=frequency,
    )
    target_id = str(origin_event_id) if origin_event_id else str(event_id)
    payload["eventId"] = target_id
    payload["updateMethod"] = int(update_method)
    payload["originEventId"] = str(origin_event_id) if origin_event_id else None
    payload["originStartDatetime"] = origin_start_datetime if origin_event_id else None
    payload["originEndDatetime"] = origin_end_datetime if origin_event_id else None
    if payload.get("eventRecurrenceRule"):
        payload["eventRecurrenceRule"]["eventRecurrenceRulesId"] = target_id

    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/event/edit/selective", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"event/edit/selective error (code {body.get('code')})")
    return {"ok": True, "eventId": str(event_id), "data": body.get("data")}


def delete_calendar_event(
    event_id: str,
    delete_method: int = 1,
    origin_event_id: Optional[str] = None,
    origin_start_datetime: Optional[str] = None,
    origin_end_datetime: Optional[str] = None,
) -> Dict[str, Any]:
    target_id = str(origin_event_id) if origin_event_id else str(event_id)
    payload = {
        "eventId": target_id,
        "deleteMethod": int(delete_method),
        "originEventId": str(origin_event_id) if origin_event_id else None,
        "originStartDatetime": origin_start_datetime if origin_event_id else None,
        "originEndDatetime": origin_end_datetime if origin_event_id else None,
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/event/delete/selective", headers=_get_headers(), json=payload)
        res.raise_for_status()
        body = res.json()

    if body.get("code") != 200:
        raise RuntimeError(body.get("msg") or f"event/delete/selective error (code {body.get('code')})")
    return {"ok": True, "eventId": str(event_id)}


# =========================================================================
# Dragon Touch Lists CRUD
# =========================================================================
def _check_dt_response(res: httpx.Response, action: str) -> Dict[str, Any]:
    res.raise_for_status()
    data = res.json()
    code = data.get("code")
    if code is not None and code != 200:
        raise RuntimeError(f"Dragon Touch {action} failed (code {code}): {data.get('msg') or data}")
    return data


def fetch_lists() -> List[Dict[str, Any]]:
    payload = {
        "deviceId": _get_device_id(),
        "pageSize": 1000,
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/user/list/list", headers=_get_headers(), json=payload)
    data = _check_dt_response(res, "fetch_lists")
    rows = data.get("rows") or (data.get("data") or {}).get("rows") or []
    result = []
    for row in rows:
        name = (row.get("listName") or "").strip()
        result.append({
            "listId": str(row.get("listId")),
            "listName": name,
            "listColor": row.get("listColor") or "#4DBAFD",
            "listLogo": row.get("listLogo") or "SUN WITH FACE",
            "listCount": int(row.get("listCount") or 0),
            "canDelete": bool(row.get("canDelete", 1)),
            "isGrocery": name.lower() in ("grocery list", "groceries"),
        })
    return result


def create_list(list_name: str, list_color: str = "#4DBAFD", list_logo: str = "SUN WITH FACE") -> Dict[str, Any]:
    payload = {
        "deviceId": _get_device_id(),
        "listName": list_name.strip(),
        "listColor": list_color or "#4DBAFD",
        "listLogo": list_logo or "SUN WITH FACE",
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/user/list", headers=_get_headers(), json=payload)
    return _check_dt_response(res, "create_list")


def edit_list(list_id: str, list_name: str, list_color: str = "#4DBAFD", list_logo: str = "SUN WITH FACE") -> Dict[str, Any]:
    payload = {
        "listId": str(list_id),
        "deviceId": _get_device_id(),
        "listName": list_name.strip(),
        "listColor": list_color or "#4DBAFD",
        "listLogo": list_logo or "SUN WITH FACE",
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/user/list/edit", headers=_get_headers(), json=payload)
    return _check_dt_response(res, "edit_list")


def delete_list(list_id: str) -> Dict[str, Any]:
    payload = {"value": [str(list_id)]}
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/user/list/delete", headers=_get_headers(), json=payload)
    return _check_dt_response(res, "delete_list")


def fetch_list_items(list_id: str) -> List[Dict[str, Any]]:
    with httpx.Client(timeout=15) as client:
        res = client.get(f"{API_BASE}/app/lists/{list_id}/items", headers=_get_headers())
    data = _check_dt_response(res, "fetch_list_items")
    rows = (data.get("data") or {}).get("rows") or data.get("rows") or []
    items = []
    for row in rows:
        is_done = bool(
            row.get("isCompleted")
            or row.get("completed")
            or row.get("completedStatus") == 1
            or row.get("status") == 1
        )
        items.append({
            "itemId": str(row.get("listItemId") or row.get("id")),
            "listId": str(row.get("listId") or list_id),
            "title": (row.get("itemName") or row.get("title") or "").strip(),
            "content": row.get("content") or "",
            "isCompleted": is_done,
            "sortOrder": row.get("sortOrder"),
        })
    return items


def add_list_item(list_id: str, title: str) -> Dict[str, Any]:
    payload = {
        "listId": str(list_id),
        "title": title.strip(),
        "remindTimeInMinutes": [],
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(f"{API_BASE}/app/lists/items", headers=_get_headers(), json=payload)
    return _check_dt_response(res, "add_list_item")


def edit_list_item(item_id: str, title: str, content: str = "") -> Dict[str, Any]:
    payload = {
        "title": title.strip(),
        "content": content or "",
        "remindTimeInMinutes": [],
        "attachments": [],
        "subTaskListItemIds": [],
        "triggerTime": "",
    }
    with httpx.Client(timeout=15) as client:
        res = client.put(f"{API_BASE}/app/lists/items/{item_id}", headers=_get_headers(), json=payload)
    return _check_dt_response(res, "edit_list_item")


def toggle_list_item_completion(item_id: str, is_completed: bool) -> Dict[str, Any]:
    payload = {"isCompleted": bool(is_completed)}
    with httpx.Client(timeout=15) as client:
        res = client.put(f"{API_BASE}/app/lists/items/{item_id}/completion", headers=_get_headers(), json=payload)
    return _check_dt_response(res, "toggle_list_item_completion")


def delete_list_items(item_ids: List[str]) -> Dict[str, Any]:
    parsed_ids = [int(i) if str(i).isdigit() else str(i) for i in item_ids]
    with httpx.Client(timeout=15) as client:
        res = client.request(
            "DELETE",
            f"{API_BASE}/app/lists/items/batch",
            headers=_get_headers(),
            json=parsed_ids,
        )
    return _check_dt_response(res, "delete_list_items")
