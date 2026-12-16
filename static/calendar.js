// Phase 4A: Dragon Touch Calendar Appointments Banner
let calendarCache = null;
let calendarLoading = false;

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
    if (res.status === 401) return; // Not logged in yet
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
    document.getElementById("chores-calendar-banner"),
    document.getElementById("cleaning-calendar-banner"),
  ].filter(Boolean);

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

  const cardHtml = `
    <div class="card" style="margin-bottom:0.85rem;padding:0.75rem 1rem">
      <div class="card-header" style="margin-bottom:0.35rem">
        <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap">
          <h3 style="margin:0;font-size:1rem">📅 Appointments</h3>
          ${statusBadge}
        </div>
        <button type="button" class="secondary small" title="Refresh calendar" onclick="loadCalendarBanner(true)">↻</button>
      </div>
      ${bodyHtml}
    </div>
  `;

  slots.forEach(el => { el.innerHTML = cardHtml; });
}

// Hook into showTab so the banner loads whenever Chores or Cleaning is opened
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
