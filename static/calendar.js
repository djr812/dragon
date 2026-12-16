// Phase 4A: Dragon Touch Calendar Appointments Banner + Busy-Day Cleaning Defer
let calendarCache = null;
let calendarLoading = false;
let calendarDeferNotice = "";

function _localIsoDate(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function _formatShortDate(isoDate) {
  if (!isoDate) return "";
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return dt.toLocaleDateString("en-AU", { weekday: "short", day: "numeric", month: "short" });
}

function _escCal(str) {
  if (typeof escapeHtml === "function") return escapeHtml(str);
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function deferTodaysCleaning() {
  if (!confirm("Push today's active cleaning tasks forward by 1 day?")) return;
  try {
    const res = await fetch("/api/cleaning/defer-today", { method: "POST" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const untilLabel = _formatShortDate(data.deferred_until);
    calendarDeferNotice = `Deferred ${data.deferred_count} active cleaning task(s) to ${untilLabel}.`;
    renderCalendarBanners();
    if (typeof loadCleaningTasks === "function") loadCleaningTasks();
  } catch (err) {
    console.error("Defer cleaning error:", err);
    alert("Could not defer cleaning tasks.");
  }
}

async function undoDeferCleaning() {
  try {
    const res = await fetch("/api/cleaning/clear-defer", { method: "POST" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    calendarDeferNotice = "";
    renderCalendarBanners();
    if (typeof loadCleaningTasks === "function") loadCleaningTasks();
  } catch (err) {
    console.error("Undo defer error:", err);
  }
}

async function loadCalendarBanner(force = false) {
  if (calendarLoading) return;
  if (calendarCache && !force) {
    renderCalendarBanners();
    return;
  }
  calendarLoading = true;
  try {
    const start = _localIsoDate(0);
    const end = _localIsoDate(6);
    const res = await fetch(`/api/calendar/events?start_date=${start}&end_date=${end}`);
    if (res.status === 401) return;
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    calendarCache = await res.json();
    renderCalendarBanners();
  } catch (err) {
    console.error("Calendar banner error:", err);
  } finally {
    calendarLoading = false;
  }
}

function renderCalendarBanners() {
  const slots = [
    { el: document.getElementById("chores-calendar-banner"), isCleaning: false },
    { el: document.getElementById("cleaning-calendar-banner"), isCleaning: true },
  ].filter(s => s.el);

  if (!slots.length || !calendarCache) return;

  const today = _localIsoDate(0);
  const events = calendarCache.events || [];
  const todayEvents = events.filter(e => e.date === today);
  const upcomingEvents = events.filter(e => e.date > today);

  const statusBadge = todayEvents.length > 0
    ? `<span class="badge" style="background:#92400e;color:#fef3c7">Busy Day · ${todayEvents.length} today</span>`
    : `<span class="badge" style="background:#065f46;color:#d1fae5">Clear today</span>`;

  const renderRow = (ev, showDate) => {
    const memberBadges = (ev.members || []).map(m =>
      `<span class="badge" style="border-left:3px solid ${_escCal(m.color)}">${_escCal(m.name)}</span>`
    ).join(" ");
    const datePrefix = showDate ? `<strong>${_escCal(_formatShortDate(ev.date))}</strong> · ` : "";
    const timePart = ev.timeLabel ? `<span class="muted">${_escCal(ev.timeLabel)}</span> ` : "";
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;padding:0.35rem 0;border-top:1px solid rgba(148,163,184,0.12)">
        <div style="font-size:0.9rem">${datePrefix}${timePart}${_escCal(ev.title)}</div>
        <div style="display:flex;gap:0.3rem;flex-wrap:wrap">${memberBadges}</div>
      </div>
    `;
  };

  let bodyHtml = "";
  if (todayEvents.length > 0) {
    bodyHtml += todayEvents.map(e => renderRow(e, false)).join("");
  }
  if (upcomingEvents.length > 0) {
    const preview = upcomingEvents.slice(0, 4);
    bodyHtml += `
      <div class="muted" style="font-size:0.78rem;margin-top:${todayEvents.length ? "0.5rem" : "0.15rem"};margin-bottom:0.2rem">
        Coming up (next 7 days)
      </div>
      ${preview.map(e => renderRow(e, true)).join("")}
    `;
  }
  if (!todayEvents.length && !upcomingEvents.length) {
    bodyHtml = `<p class="muted" style="margin:0.25rem 0 0;font-size:0.88rem">No appointments in the next 7 days.</p>`;
  }

  slots.forEach(({ el, isCleaning }) => {
    const deferBtn = (isCleaning && todayEvents.length > 0)
      ? `<button type="button" class="secondary small" onclick="deferTodaysCleaning()">⏭️ Defer Today's Cleaning (+1d)</button>`
      : "";

    const noticeHtml = (isCleaning && calendarDeferNotice)
      ? `<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;margin-top:0.5rem;padding:0.4rem 0.6rem;border-radius:6px;background:rgba(16,185,129,0.12);font-size:0.85rem">
           <span>✅ ${_escCal(calendarDeferNotice)}</span>
           <button type="button" class="secondary small" onclick="undoDeferCleaning()">Undo</button>
         </div>`
      : "";

    el.innerHTML = `
      <div class="card" style="margin-bottom:0.85rem;padding:0.75rem 1rem">
        <div class="card-header" style="margin-bottom:0.35rem">
          <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap">
            <h3 style="margin:0;font-size:1rem">📅 Appointments</h3>
            ${statusBadge}
          </div>
          <div style="display:flex;align-items:center;gap:0.4rem;flex-wrap:wrap">
            ${deferBtn}
            <button type="button" class="secondary small" title="Refresh calendar" onclick="loadCalendarBanner(true)">↻</button>
          </div>
        </div>
        ${bodyHtml}
        ${noticeHtml}
      </div>
    `;
  });
}

(function attachCalendarTabHook() {
  const origShowTab = window.showTab;
  if (typeof origShowTab === "function") {
    window.showTab = function(tabName) {
      const result = origShowTab.apply(this, arguments);
      if (tabName === "chores" || tabName === "cleaning") {
        loadCalendarBanner(false);
      }
      return result;
    };
  }
  document.addEventListener("DOMContentLoaded", () => {
    loadCalendarBanner(false);
  });
})();


// =========================================================================
// Dedicated Calendar Tab (Day / 7-Day / 30-Day Agenda View)
// =========================================================================
let calTabMode = "week"; // "day" | "week" | "month"
let calTabOffsetDays = 0;
let calTabMemberFilter = "All";
let calTabEvents = [];

function _calWindowRange() {
  const start = _localIsoDate(calTabOffsetDays);
  const span = calTabMode === "day" ? 0 : calTabMode === "week" ? 6 : 29;
  const end = _localIsoDate(calTabOffsetDays + span);
  return { start, end, span };
}

function _formatFullDayHeader(isoDate) {
  const today = _localIsoDate(0);
  const tomorrow = _localIsoDate(1);
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  const label = dt.toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "short" });
  if (isoDate === today) return `Today · ${label}`;
  if (isoDate === tomorrow) return `Tomorrow · ${label}`;
  return label;
}

function setCalendarRangeMode(mode) {
  calTabMode = mode;
  loadCalendarTab(true);
}

function shiftCalendarDate(direction) {
  const step = calTabMode === "day" ? 1 : calTabMode === "week" ? 7 : 30;
  calTabOffsetDays += direction * step;
  loadCalendarTab(true);
}

function resetCalendarDate() {
  calTabOffsetDays = 0;
  loadCalendarTab(true);
}

function setCalendarMemberFilter(memberId) {
  calTabMemberFilter = memberId;
  renderCalendarTab();
}

async function loadCalendarTab(force = false) {
  const listEl = document.getElementById("cal-agenda-list");
  const errEl = document.getElementById("cal-error");
  const rangeEl = document.getElementById("cal-range-label");
  if (!listEl) return;

  const { start, end } = _calWindowRange();
  rangeEl.textContent = start === end
    ? _formatFullDayHeader(start)
    : `${_formatShortDate(start)} – ${_formatShortDate(end)}`;

  errEl.style.display = "none";
  listEl.innerHTML = `<p class="muted" style="padding:0.5rem 0">Syncing calendar with Dragon Touch...</p>`;

  try {
    const fetchEnd = calTabMode === "day" ? _localIsoDate(calTabOffsetDays + 7) : end;
    const res = await fetch(
      `/api/calendar/events?start_date=${encodeURIComponent(start)}&end_date=${encodeURIComponent(fetchEnd)}`,
      { cache: "no-store" }
    );
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load calendar events");
    if (Array.isArray(data.categories) && data.categories.length) calAvailableMembers = data.categories;
    const allEvents = data.events || [];
    calTabEvents = calTabMode === "day" ? allEvents.filter(ev => ev.date === start) : allEvents;
    renderCalendarTab();
  } catch (err) {
    errEl.textContent = `Calendar sync error: ${err.message}`;
    errEl.style.display = "block";
    listEl.innerHTML = "";
  }
}

function renderCalendarTab() {
  const modeEl = document.getElementById("cal-mode-chips");
  const memberEl = document.getElementById("cal-member-chips");
  const summaryEl = document.getElementById("cal-summary");
  const listEl = document.getElementById("cal-agenda-list");
  if (!listEl) return;

  // 1. Range mode chips
  const modes = [
    { key: "day", label: "Day" },
    { key: "week", label: "7 Days" },
    { key: "month", label: "30 Days" },
  ];
  modeEl.innerHTML = modes.map(m =>
    `<button type="button" class="chip ${calTabMode === m.key ? "active" : ""}" onclick="setCalendarRangeMode('${m.key}')">${m.label}</button>`
  ).join("");

  // 2. Collect unique members across loaded events
  const memberMap = new Map();
  calTabEvents.forEach(ev => {
    (ev.members || []).forEach(m => {
      if (m && m.id && !memberMap.has(m.id)) {
        memberMap.set(m.id, m);
      }
    });
  });
  const members = Array.from(memberMap.values());
  if (calTabMemberFilter !== "All" && !memberMap.has(calTabMemberFilter)) {
    calTabMemberFilter = "All";
  }

  memberEl.innerHTML = [
    `<button type="button" class="chip ${calTabMemberFilter === "All" ? "active" : ""}" onclick="setCalendarMemberFilter('All')">All (${calTabEvents.length})</button>`,
    ...members.map(m => {
      const count = calTabEvents.filter(ev => (ev.members || []).some(em => em.id === m.id)).length;
      return `
        <button type="button" class="chip ${calTabMemberFilter === m.id ? "active" : ""}" onclick="setCalendarMemberFilter('${_escCal(m.id)}')">
          <span class="member-dot" style="background:${_escCal(m.color)}"></span>
          ${_escCal(m.name)} (${count})
        </button>
      `;
    }),
  ].join("");

  // 3. Filter events
  const visible = calTabMemberFilter === "All"
    ? calTabEvents
    : calTabEvents.filter(ev => (ev.members || []).some(m => m.id === calTabMemberFilter));

  summaryEl.textContent = visible.length === 1
    ? "1 appointment scheduled"
    : `${visible.length} appointments scheduled`;

  if (visible.length === 0) {
    listEl.innerHTML = `<p class="muted" style="padding:0.75rem 0">No appointments scheduled for this period.</p>`;
    return;
  }

  // 4. Group by date
  const byDate = new Map();
  visible.forEach(ev => {
    const dKey = ev.date || "Undated";
    if (!byDate.has(dKey)) byDate.set(dKey, []);
    byDate.get(dKey).push(ev);
  });

  const sortedDates = Array.from(byDate.keys()).sort();
  const today = _localIsoDate(0);

  listEl.innerHTML = sortedDates.map(dKey => {
    const dayEvents = byDate.get(dKey);
    const isToday = dKey === today;
    const rows = dayEvents.map(ev => {
      const primaryColor = (ev.members && ev.members[0] && ev.members[0].color) || "#38bdf8";
      const memberBadges = (ev.members || []).map(m =>
        `<span class="badge" style="border-left:3px solid ${_escCal(m.color)}">${_escCal(m.name)}</span>`
      ).join(" ");
      const timeLabel = ev.timeLabel || (ev.isAllDay ? "All day" : "");
      const desc = ev.description ? `<div class="muted" style="font-size:0.82rem;margin-top:0.2rem">${_escCal(ev.description)}</div>` : "";
      const loc = ev.location ? `<div class="muted" style="font-size:0.8rem;margin-top:0.15rem">📍 ${_escCal(ev.location)}</div>` : "";

      return `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;padding:0.6rem 0.75rem;margin-bottom:0.45rem;border-radius:8px;background:rgba(148,163,184,0.08);border-left:4px solid ${_escCal(primaryColor)}">
          <div style="min-width:0">
            <div style="font-weight:600;font-size:0.95rem">${_escCal(ev.title)}</div>
            ${timeLabel ? `<div class="muted" style="font-size:0.82rem;margin-top:0.15rem">🕒 ${_escCal(timeLabel)}</div>` : ""}
            ${desc}
            ${loc}
          </div>
          <div style="display:flex;align-items:center;gap:0.35rem;flex-wrap:wrap;flex-shrink:0">
            ${memberBadges}
            <button type="button" class="secondary small" title="Edit event" style="padding:0.2rem 0.45rem;opacity:0.85" onclick="openCalEventModal('${_escCal(ev.eventId)}')">✏️</button>
            <button type="button" class="secondary small" title="Delete event" style="padding:0.2rem 0.45rem;opacity:0.8" onclick="deleteCalEvent('${_escCal(ev.eventId)}', '${_escCal((ev.title || "").replace(/\\/g, "\\\\").replace(/'/g, "\\'"))}')">🗑️</button>
          </div>
        </div>
      `;
    }).join("");

    return `
      <div style="margin-bottom:1rem">
        <div style="font-weight:700;font-size:0.9rem;padding:0.35rem 0;margin-bottom:0.45rem;border-bottom:1px solid rgba(148,163,184,0.2);${isToday ? "color:#38bdf8;" : ""}">
          ${_escCal(_formatFullDayHeader(dKey))}
        </div>
        ${rows}
      </div>
    `;
  }).join("");
}


// =========================================================================
// Calendar Event CRUD Modal (Create / Edit / Delete)
// =========================================================================
let editingCalEvent = null;
let calAvailableMembers = [];

async function _ensureCalMembers() {
  if (calAvailableMembers.length > 0) return calAvailableMembers;
  calAvailableMembers = [
    { id: "2073209315899817986", name: "Dave", color: "#4DBAFD" },
    { id: "2073609089698316289", name: "Chrissy", color: "#FF8200" },
    { id: "2073695641271787521", name: "Zie", color: "#EF64C6" },
    { id: "2073612763966660628", name: "Chris and Dave", color: "#17C096" },
    { id: "2087660550443618306", name: "Uncategorized", color: "#E46E7A" },
  ];
  return calAvailableMembers;
}

function toggleCalAllDay() {
  const isAllDay = document.getElementById("cal-ev-allday").checked;
  document.getElementById("cal-ev-time-row").style.display = isAllDay ? "none" : "flex";
}

async function openCalEventModal(eventId = null) {
  const errEl = document.getElementById("cal-modal-error");
  errEl.style.display = "none";

  editingCalEvent = eventId
    ? calTabEvents.find(ev => String(ev.eventId) === String(eventId)) || null
    : null;

  const isEdit = Boolean(editingCalEvent);
  document.getElementById("cal-modal-title").textContent = isEdit ? "Edit Calendar Event" : "Add Calendar Event";
  document.getElementById("cal-save-btn").textContent = isEdit ? "Save Changes" : "Save Event";

  const members = await _ensureCalMembers();
  const selectedIds = isEdit
    ? new Set((editingCalEvent.members || []).map(m => String(m.id)))
    : new Set(
        calTabMemberFilter !== "All"
          ? [String(calTabMemberFilter)]
          : members.length ? [String(members[0].id)] : []
      );

  const membersBox = document.getElementById("cal-ev-members");
  membersBox.innerHTML = members.length
    ? members.map(m => `
        <label style="display:inline-flex;align-items:center;gap:0.35rem;padding:0.3rem 0.55rem;border-radius:6px;background:rgba(148,163,184,0.12);border-left:3px solid ${_escCal(m.color)};cursor:pointer;font-size:0.85rem">
          <input type="checkbox" name="cal-ev-member" value="${_escCal(m.id)}" ${selectedIds.has(String(m.id)) ? "checked" : ""} />
          ${_escCal(m.name)}
        </label>
      `).join("")
    : `<span class="muted" style="font-size:0.82rem">Default calendar member will be used.</span>`;

  if (isEdit) {
    document.getElementById("cal-ev-title").value = editingCalEvent.title || "";
    document.getElementById("cal-ev-date").value = editingCalEvent.date || _localIsoDate(calTabOffsetDays);
    document.getElementById("cal-ev-allday").checked = Boolean(editingCalEvent.isAllDay);
    const startPart = (editingCalEvent.startLocal || "").split(" ")[1] || "09:00";
    const endPart = (editingCalEvent.endLocal || "").split(" ")[1] || "10:00";
    document.getElementById("cal-ev-start").value = startPart.slice(0, 5);
    document.getElementById("cal-ev-end").value = endPart.slice(0, 5);
    document.getElementById("cal-ev-freq").value = editingCalEvent.isRecurring ? "weekly" : "once";
    document.getElementById("cal-ev-address").value = editingCalEvent.address || editingCalEvent.location || "";
    document.getElementById("cal-ev-desc").value = editingCalEvent.description || "";
  } else {
    document.getElementById("cal-ev-title").value = "";
    document.getElementById("cal-ev-date").value = _localIsoDate(calTabOffsetDays);
    document.getElementById("cal-ev-allday").checked = false;
    document.getElementById("cal-ev-start").value = "09:00";
    document.getElementById("cal-ev-end").value = "10:00";
    document.getElementById("cal-ev-freq").value = "once";
    document.getElementById("cal-ev-address").value = "";
    document.getElementById("cal-ev-desc").value = "";
  }

  toggleCalAllDay();
  document.getElementById("cal-event-modal").classList.add("open");
  setTimeout(() => document.getElementById("cal-ev-title").focus(), 50);
}

function closeCalEventModal() {
  editingCalEvent = null;
  document.getElementById("cal-event-modal").classList.remove("open");
}

async function saveCalEvent() {
  const errEl = document.getElementById("cal-modal-error");
  errEl.style.display = "none";

  const title = document.getElementById("cal-ev-title").value.trim();
  const date = document.getElementById("cal-ev-date").value;
  if (!title) {
    errEl.textContent = "Please enter an event title.";
    errEl.style.display = "block";
    return;
  }
  if (!date) {
    errEl.textContent = "Please pick a date.";
    errEl.style.display = "block";
    return;
  }

  const isAllDay = document.getElementById("cal-ev-allday").checked;
  const startTime = document.getElementById("cal-ev-start").value || "09:00";
  const endTime = document.getElementById("cal-ev-end").value || "10:00";
  const frequency = document.getElementById("cal-ev-freq").value || "once";
  const address = document.getElementById("cal-ev-address").value.trim();
  const description = document.getElementById("cal-ev-desc").value.trim();
  const memberIds = Array.from(document.querySelectorAll('input[name="cal-ev-member"]:checked')).map(el => el.value);
  if (memberIds.length === 0) {
    errEl.textContent = "Please select at least one calendar.";
    errEl.style.display = "block";
    return;
  }

  const isEdit = Boolean(editingCalEvent);
  const btn = document.getElementById("cal-save-btn");
  btn.disabled = true;
  btn.textContent = "Saving...";

  try {
    const url = isEdit
      ? `/api/calendar/events/${encodeURIComponent(editingCalEvent.eventId)}`
      : "/api/calendar/events";
    const method = isEdit ? "PUT" : "POST";

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        date,
        start_time: startTime,
        end_time: endTime,
        is_all_day: isAllDay,
        description,
        address,
        member_ids: memberIds.length ? memberIds : null,
        frequency,
        update_method: 1,
        origin_event_id: isEdit ? (editingCalEvent.originEventId || null) : null,
        origin_start_datetime: isEdit ? (editingCalEvent.startUtc || null) : null,
        origin_end_datetime: isEdit ? (editingCalEvent.endUtc || null) : null,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save event");

    closeCalEventModal();
    await loadCalendarTab(true);
    loadCalendarBanner(true);
  } catch (err) {
    errEl.textContent = err.message;
    errEl.style.display = "block";
  } finally {
    btn.disabled = false;
    btn.textContent = isEdit ? "Save Changes" : "Save Event";
  }
}

async function deleteCalEvent(eventId, title) {
  if (!confirm(`Delete "${title}" from Dragon Touch Calendar?`)) return;
  const errEl = document.getElementById("cal-error");
  errEl.style.display = "none";

  try {
    const evObj = calTabEvents.find(ev => String(ev.eventId) === String(eventId));
    const params = new URLSearchParams({ delete_method: "1" });
    if (evObj && evObj.originEventId) {
      params.set("origin_event_id", evObj.originEventId);
      if (evObj.startUtc) params.set("origin_start_datetime", evObj.startUtc);
      if (evObj.endUtc) params.set("origin_end_datetime", evObj.endUtc);
    }
    const res = await fetch(`/api/calendar/events/${encodeURIComponent(eventId)}?${params.toString()}`, {
      method: "DELETE",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete event");
    await loadCalendarTab(true);
    loadCalendarBanner(true);
  } catch (err) {
    errEl.textContent = `Could not delete event: ${err.message}`;
    errEl.style.display = "block";
  }
}
