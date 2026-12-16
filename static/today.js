// =========================================================================
// Today Summary Landing Page
// =========================================================================
let todayLoadedOnce = false;

function _escToday(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function _todayIso(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function _todayPrettyDate() {
  return new Date().toLocaleDateString("en-AU", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

function _todayGreeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

async function _fetchJsonSafe(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function loadTodayTab(force = false) {
  if (todayLoadedOnce && !force) return;
  todayLoadedOnce = true;

  const titleEl = document.getElementById("today-greeting");
  const dateEl = document.getElementById("today-date-label");
  if (titleEl) titleEl.textContent = `${_todayGreeting()} — Today at a Glance`;
  if (dateEl) dateEl.textContent = _todayPrettyDate();

  const today = _todayIso(0);
  const plus7 = _todayIso(7);

  const [calRes, tasksRes, mealsRes, cleanRes, grocRes] = await Promise.allSettled([
    _fetchJsonSafe(`/api/calendar/events?start_date=${today}&end_date=${plus7}`),
    _fetchJsonSafe(`/api/ecalendar/tasks?date=${today}`),
    _fetchJsonSafe(`/api/meals/plans?start_date=${today}&end_date=${today}`),
    _fetchJsonSafe(`/api/cleaning`),
    _fetchJsonSafe(`/api/groceries`),
  ]);

  _renderTodayCalendar(calRes, today);
  _renderTodayChores(tasksRes);
  _renderTodayMeals(mealsRes, today);
  _renderTodayCleaning(cleanRes, today);
  _renderTodayGroceries(grocRes);
}

function _renderTodayCalendar(result, today) {
  const el = document.getElementById("today-cal-body");
  if (!el) return;
  if (result.status !== "fulfilled") {
    el.innerHTML = `<p class="muted" style="margin:0">Couldn't load calendar events.</p>`;
    return;
  }
  const events = (result.value.events || []).filter(ev => ev.date === today);
  if (!events.length) {
    el.innerHTML = `<p class="muted" style="margin:0">No appointments on the calendar today.</p>`;
    return;
  }
  el.innerHTML = events.map(ev => {
    const timeStr = ev.isAllDay ? "All day" : (ev.timeLabel || "Timed");
    const badges = (ev.members || []).map(m =>
      `<span style="font-size:0.72rem;padding:0.12rem 0.45rem;border-radius:999px;background:${_escToday(m.color || "#64748b")}22;border:1px solid ${_escToday(m.color || "#64748b")};color:inherit">${_escToday(m.name)}</span>`
    ).join(" ");
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;padding:0.45rem 0;border-bottom:1px solid rgba(148,163,184,0.14)">
        <div>
          <div style="font-weight:600">${_escToday(ev.title)}</div>
          <div class="muted" style="font-size:0.82rem">${_escToday(timeStr)}${ev.address ? " · " + _escToday(ev.address) : ""}</div>
        </div>
        <div style="display:flex;gap:0.25rem;flex-wrap:wrap;justify-content:flex-end">${badges}</div>
      </div>
    `;
  }).join("");
}

function _renderTodayChores(result) {
  const el = document.getElementById("today-chores-body");
  if (!el) return;
  if (result.status !== "fulfilled") {
    el.innerHTML = `<p class="muted" style="margin:0">Couldn't load routines &amp; chores.</p>`;
    return;
  }
  const data = result.value || {};
  const tasks = data.tasks || data.items || [];
  if (!tasks.length) {
    el.innerHTML = `<p class="muted" style="margin:0">No routines or chores scheduled for today.</p>`;
    return;
  }

  const isDone = t => Boolean(t.completed || t.isCompleted || t.completedStatus === 1);
  const isRoutine = t => Number(t.taskMode) === 1 || t.isRoutine === true || Number(t.routinePeriod) > 0;
  const periodMeta = {
    1: { icon: "☀️", label: "Morning", order: 1 },
    2: { icon: "🌤️", label: "Afternoon", order: 2 },
    3: { icon: "🌙", label: "Evening", order: 3 },
  };

  const routines = tasks
    .filter(isRoutine)
    .sort((a, b) => (periodMeta[Number(a.routinePeriod)]?.order || 99) - (periodMeta[Number(b.routinePeriod)]?.order || 99));
  const chores = tasks.filter(t => !isRoutine(t));

  const renderGroup = (heading, list, showPeriod) => {
    const doneCount = list.filter(isDone).length;
    const remaining = list.filter(t => !isDone(t));
    let body = "";
    if (!list.length) {
      body = `<div class="muted" style="font-size:0.84rem">None scheduled today.</div>`;
    } else if (!remaining.length) {
      body = `<div class="muted" style="font-size:0.84rem">All caught up!</div>`;
    } else {
      body = remaining.slice(0, 6).map(t => {
        const meta = showPeriod ? periodMeta[Number(t.routinePeriod)] : null;
        const prefix = meta ? `${meta.icon} ` : "• ";
        return `<div style="padding:0.28rem 0;border-bottom:1px solid rgba(148,163,184,0.12);font-size:0.88rem">${prefix}${_escToday(t.title || t.name || "Untitled")}</div>`;
      }).join("");
      if (remaining.length > 6) {
        body += `<div class="muted" style="font-size:0.8rem;margin-top:0.3rem">+ ${remaining.length - 6} more remaining</div>`;
      }
    }
    return `
      <div style="margin-bottom:0.85rem">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.3rem">
          <strong style="font-size:0.9rem">${heading}</strong>
          <span class="muted" style="font-size:0.8rem">${doneCount} / ${list.length} done</span>
        </div>
        ${body}
      </div>
    `;
  };

  el.innerHTML =
    renderGroup("🔁 Routines", routines, true) +
    renderGroup("✅ Chores", chores, false);
}

function _renderTodayMeals(result, today) {
  const el = document.getElementById("today-meals-body");
  if (!el) return;
  if (result.status !== "fulfilled") {
    el.innerHTML = `<p class="muted" style="margin:0">Couldn't load today's meal plan.</p>`;
    return;
  }
  const raw = result.value;
  const plans = Array.isArray(raw) ? raw : (raw.plans || raw.meals || raw.items || []);
  const todaysMeals = plans.filter(p => {
    const d = (p.date || p.plan_date || p.mealDate || "").slice(0, 10);
    return !d || d === today;
  });
  if (!todaysMeals.length) {
    el.innerHTML = `<p class="muted" style="margin:0">No meals planned for today yet.</p>`;
    return;
  }
  el.innerHTML = todaysMeals.map(m => {
    const label = m.category_name || m.categoryName || m.meal_type || "Meal";
    const title = m.recipeName || m.title || m.recipe_name || m.mealName || m.name || "Planned meal";
    const remark = m.mealRemark ? ` <span class="muted" style="font-size:0.82rem">(${_escToday(m.mealRemark)})</span>` : "";
    return `
      <div style="padding:0.35rem 0;border-bottom:1px solid rgba(148,163,184,0.12);font-size:0.9rem">
        <span class="muted" style="font-size:0.8rem;text-transform:uppercase;margin-right:0.4rem">${_escToday(label)}</span>
        <strong>${_escToday(title)}</strong>${remark}
      </div>
    `;
  }).join("");
}

function _renderTodayCleaning(result, today) {
  const el = document.getElementById("today-cleaning-body");
  if (!el) return;
  if (result.status !== "fulfilled") {
    el.innerHTML = `<p class="muted" style="margin:0">Couldn't load cleaning tasks.</p>`;
    return;
  }
  const raw = result.value;
  const items = Array.isArray(raw) ? raw : (raw.tasks || raw.items || []);
  const deferred = items.filter(t => t.deferred_until && t.deferred_until > today).length;
  const active = items.length - deferred;
  el.innerHTML = `
    <div style="font-size:1.25rem;font-weight:700">${active} active</div>
    <div class="muted" style="font-size:0.82rem">${deferred > 0 ? `${deferred} deferred` : "Ready to tackle"}</div>
  `;
}

function _renderTodayGroceries(result) {
  const el = document.getElementById("today-groceries-body");
  if (!el) return;
  if (result.status !== "fulfilled") {
    el.innerHTML = `<p class="muted" style="margin:0">Couldn't load groceries.</p>`;
    return;
  }
  const raw = result.value;
  const items = Array.isArray(raw) ? raw : (raw.items || raw.groceries || []);
  const toBuy = items.filter(i => !i.checked && !i.is_checked).length;
  el.innerHTML = `
    <div style="font-size:1.25rem;font-weight:700">${toBuy} to buy</div>
    <div class="muted" style="font-size:0.82rem">${toBuy === 0 ? "List is clear!" : "Waiting on your list"}</div>
  `;
}
