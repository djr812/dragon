let ecalData = { date: "", members: [], tasks: [] };
let selectedMemberId = "All";
let choreDateOffset = 0;

function shiftChoreDate(delta) {
  choreDateOffset += delta;
  loadECalendarChores();
}

function resetChoreDate() {
  choreDateOffset = 0;
  loadECalendarChores();
}

function setMemberFilter(memberId) {
  selectedMemberId = memberId;
  renderECalendarChores();
}

async function loadECalendarChores() {
  const dateStr = getLocalDateStr(choreDateOffset);
  document.getElementById("chore-date-label").textContent = choreDateOffset === 0 ? "Today" : dateStr;
  const errBox = document.getElementById("ecal-error");
  errBox.style.display = "none";
  document.getElementById("ecal-task-list").innerHTML = `<li class="muted" style="padding:0.5rem 0">Syncing with Dragon Touch...</li>`;

  try {
    const res = await fetch(`/api/ecalendar/tasks?date=${encodeURIComponent(dateStr)}`, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load Dragon Touch chores");
    ecalData = data;
    renderECalendarChores();
  } catch (err) {
    errBox.textContent = `Dragon Touch sync error: ${err.message}`;
    errBox.style.display = "block";
    document.getElementById("ecal-task-list").innerHTML = "";
  }
}

function renderECalendarChores() {
  const tasks = ecalData.tasks || [];
  const members = ecalData.members || [];

  const chipHtml = [
    `<button type="button" class="chip ${selectedMemberId === "All" ? "active" : ""}" onclick="setMemberFilter('All')">All (${tasks.length})</button>`,
    ...members.map(m => {
      const mTasks = tasks.filter(t => (t.members || []).some(tm => tm.id === m.id));
      const mDone = mTasks.filter(t => t.completedStatus === 1).length;
      const mStars = mTasks.filter(t => t.completedStatus === 1).reduce((s, t) => s + (t.starCount || 0), 0);
      return `
        <button type="button" class="chip ${selectedMemberId === m.id ? "active" : ""}" onclick="setMemberFilter('${escapeHtml(m.id)}')">
          <span class="member-dot" style="background:${escapeHtml(m.color)}"></span>
          ${escapeHtml(m.name)} (${mDone}/${mTasks.length} · ★${mStars})
        </button>
      `;
    })
  ].join("");
  document.getElementById("ecal-member-chips").innerHTML = chipHtml;

  const visible = selectedMemberId === "All"
    ? tasks
    : tasks.filter(t => (t.members || []).some(m => m.id === selectedMemberId));

  const doneCount = visible.filter(t => t.completedStatus === 1).length;
  const earnedStars = visible.filter(t => t.completedStatus === 1).reduce((s, t) => s + (t.starCount || 0), 0);
  const totalStars = visible.reduce((s, t) => s + (t.starCount || 0), 0);
  document.getElementById("ecal-summary").textContent =
    `${doneCount} of ${visible.length} completed · ★ ${earnedStars} / ${totalStars} stars`;

  const ul = document.getElementById("ecal-task-list");
  if (visible.length === 0) {
    ul.innerHTML = `<li class="muted" style="padding:0.5rem 0">No chores scheduled for this day.</li>`;
    return;
  }

  const sorted = visible.slice().sort((a, b) => a.completedStatus - b.completedStatus);
  ul.innerHTML = sorted.map(t => {
    const isDone = t.completedStatus === 1;
    const starBadge = t.starCount ? `<span class="badge star">★ ${t.starCount}</span>` : "";
    const memberBadges = (t.members || []).map(m =>
      `<span class="badge" style="border-left:3px solid ${escapeHtml(m.color)}">${escapeHtml(m.name)}</span>`
    ).join("");
    const subParts = [t.description, t.recurrence || (t.isAnyTime ? "Anytime" : "")].filter(Boolean);
    return `
      <li class="item ${isDone ? "checked" : ""}">
        <div class="item-main" onclick="toggleECalendarTask('${escapeHtml(t.eventId)}', ${t.taskMode})">
          <span class="check-circle">${isDone ? "✓" : "○"}</span>
          <div style="min-width:0">
            <div class="item-text">
              <span class="chore-title">${escapeHtml(t.title)}</span>${starBadge}${memberBadges}
            </div>
            ${subParts.length ? `<div class="time-label">${escapeHtml(subParts.join(" · "))}</div>` : ""}
          </div>
        </div>
      </li>
    `;
  }).join("");
}

async function toggleECalendarTask(eventId, taskMode) {
  const task = (ecalData.tasks || []).find(t => t.eventId === eventId && t.taskMode === taskMode);
  if (!task) return;

  const targetStatus = task.completedStatus === 1 ? 0 : 1;
  const errBox = document.getElementById("ecal-error");
  errBox.style.display = "none";

  try {
    const res = await fetch("/api/ecalendar/complete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        eventId: task.eventId,
        taskMode: task.taskMode,
        routineSourceEventId: task.routineSourceEventId,
        routineInstanceDate: task.routineInstanceDate,
        routinePeriod: task.routinePeriod || 1,
        startDatetime: task.startDatetime,
        version: task.version,
        targetCompletedStatus: targetStatus,
        completeUserCalendarCategoryId: task.primaryMemberId,
        taskTimeoutPenaltyStarPercent: task.taskTimeoutPenaltyStarPercent || "0",
        taskTimeoutPenaltyStarCount: task.taskTimeoutPenaltyStarCount || "0",
        taskTimeoutStatus: task.taskTimeoutStatus || "0"
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to update Dragon Touch");

    const updated = data.data || {};
    task.completedStatus = updated.completedStatus !== undefined ? Number(updated.completedStatus) : targetStatus;
    if (updated.version !== undefined && updated.version !== null) {
      task.version = Number(updated.version);
    }
    renderECalendarChores();
  } catch (err) {
    errBox.textContent = `Could not update chore: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function loadLocalChoreReports() {
  const res = await fetch("/api/chores/overview?days=7", { cache: "no-store" });
  const data = await res.json();
  const box = document.getElementById("chore-summaries");
  box.innerHTML = data.users.map(u => {
    const width = Math.min(100, Math.max(0, u.target_pct));
    return `
      <div style="margin-bottom:1rem">
        <div style="display:flex;justify-content:space-between">
          <strong>${escapeHtml(u.name)}</strong>
          <span>${u.total_points} / ${u.weekly_target_points} pts (${u.target_pct}%)</span>
        </div>
        <div class="bar-bg"><div class="bar-fill" style="width:${width}%"></div></div>
        <div style="display:flex;justify-content:space-between;font-size:0.85rem">
          <span>Completed: ${u.completed_count} chores | ${u.target_met ? "Target Met" : "In Progress"}</span>
          <a class="pdf-link" href="/api/reports/users/${u.id}/pdf?days=7" target="_blank">Download PDF Report</a>
        </div>
      </div>
    `;
  }).join("");
}
