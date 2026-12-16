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
