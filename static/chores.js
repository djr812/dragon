let ecalData = { date: "", members: [], tasks: [] };
let selectedMemberId = "All";
let selectedTaskType = "all"; // "all" | "routines" | "chores"
let choreDateOffset = 0;
let editingECalTask = null;

const ROUTINE_PERIODS = {
  1: { label: "Morning Routine", icon: "☀️", order: 1 },
  2: { label: "Afternoon Routine", icon: "🌤️", order: 2 },
  3: { label: "Evening Routine", icon: "🌙", order: 3 },
};

function getRoutineMeta(period) {
  return ROUTINE_PERIODS[Number(period)] || { label: "Routine", icon: "🔁", order: 99 };
}

function guessFreqValue(recurrenceText) {
  const s = (recurrenceText || "").toLowerCase();
  if (!s) return "once";
  if (s.includes("daily") || s.includes("every day")) return "daily";
  if (s.includes("fortnight") || s.includes("2 week")) return "fortnightly";
  if (s.includes("week")) return "weekly";
  if (s.includes("month")) return "monthly";
  return "daily";
}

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

function setTaskTypeFilter(type) {
  selectedTaskType = type;
  renderECalendarChores();
}

function toggleRoutinePeriodField() {
  const isRoutine = document.getElementById("ecal-task-mode").value === "1";
  document.getElementById("ecal-routine-period-wrap").style.display = isRoutine ? "block" : "none";
}

function openECalTaskModal(eventId = null, taskMode = 0) {
  const errBox = document.getElementById("ecal-modal-error");
  errBox.style.display = "none";

  editingECalTask = eventId
    ? (ecalData.tasks || []).find(t => t.eventId === eventId && Number(t.taskMode) === Number(taskMode)) || null
    : null;

  const isEdit = Boolean(editingECalTask);
  const modeSelect = document.getElementById("ecal-task-mode");
  const titleEl = document.getElementById("ecal-modal-title");
  const saveBtn = document.getElementById("ecal-save-btn");

  const memberSelect = document.getElementById("ecal-task-member");
  const members = ecalData.members || [];
  memberSelect.innerHTML = members.length
    ? members.map(m => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}</option>`).join("")
    : `<option value="">Default Member</option>`;

  if (isEdit) {
    const isRoutine = Number(editingECalTask.taskMode) === 1;
    titleEl.textContent = isRoutine ? "Edit Routine" : "Edit Chore";
    saveBtn.textContent = "Save Changes";
    modeSelect.value = isRoutine ? "1" : "0";
    modeSelect.disabled = true;
    document.getElementById("ecal-routine-period").value = String(editingECalTask.routinePeriod || 1);
    document.getElementById("ecal-task-title").value = editingECalTask.title || "";
    document.getElementById("ecal-task-desc").value = editingECalTask.description || "";
    document.getElementById("ecal-task-freq").value = guessFreqValue(editingECalTask.recurrence);
    document.getElementById("ecal-task-stars").value = String(editingECalTask.starCount ?? 1);
    const primaryId = editingECalTask.primaryMemberId || (editingECalTask.members && editingECalTask.members[0] && editingECalTask.members[0].id);
    if (primaryId && members.some(m => m.id === primaryId)) {
      memberSelect.value = primaryId;
    }
  } else {
    titleEl.textContent = "Add Chore or Routine";
    saveBtn.textContent = "Save to Board";
    modeSelect.value = selectedTaskType === "routines" ? "1" : "0";
    modeSelect.disabled = false;
    document.getElementById("ecal-routine-period").value = "1";
    document.getElementById("ecal-task-title").value = "";
    document.getElementById("ecal-task-desc").value = "";
    document.getElementById("ecal-task-freq").value = "daily";
    document.getElementById("ecal-task-stars").value = "1";
    if (selectedMemberId !== "All" && members.some(m => m.id === selectedMemberId)) {
      memberSelect.value = selectedMemberId;
    }
  }

  toggleRoutinePeriodField();
  document.getElementById("ecal-task-modal").classList.add("open");
  setTimeout(() => document.getElementById("ecal-task-title").focus(), 50);
}

function closeECalTaskModal() {
  editingECalTask = null;
  document.getElementById("ecal-task-modal").classList.remove("open");
}

async function saveECalTask() {
  const errBox = document.getElementById("ecal-modal-error");
  errBox.style.display = "none";

  const title = document.getElementById("ecal-task-title").value.trim();
  if (!title) {
    errBox.textContent = "Please enter a title.";
    errBox.style.display = "block";
    return;
  }

  const taskMode = Number(document.getElementById("ecal-task-mode").value || 0);
  const routinePeriod = taskMode === 1 ? Number(document.getElementById("ecal-routine-period").value || 1) : null;
  const memberId = document.getElementById("ecal-task-member").value || null;
  const freq = document.getElementById("ecal-task-freq").value || "daily";
  const stars = Number(document.getElementById("ecal-task-stars").value || 0);
  const desc = document.getElementById("ecal-task-desc").value.trim();
  const isEdit = Boolean(editingECalTask);

  const btn = document.getElementById("ecal-save-btn");
  btn.disabled = true;
  btn.textContent = "Saving...";

  try {
    const payload = {
      title,
      description: desc,
      frequency: freq,
      stars,
      member_id: memberId,
      start_date: getLocalDateStr(choreDateOffset),
      task_mode: taskMode,
      routine_period: routinePeriod,
    };

    let url = "/api/ecalendar/tasks";
    let method = "POST";

    if (isEdit) {
      url = `/api/ecalendar/tasks/${encodeURIComponent(editingECalTask.eventId)}`;
      method = "PUT";
      payload.version = Number(editingECalTask.version || 1);
      payload.update_method = 1;
      if (editingECalTask.routineSourceEventId) {
        payload.routine_source_event_id = String(editingECalTask.routineSourceEventId);
      }
      if (editingECalTask.routineInstanceDate) {
        payload.routine_instance_date = String(editingECalTask.routineInstanceDate);
      }
    }

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save task");
    closeECalTaskModal();
    await loadECalendarChores();
  } catch (err) {
    errBox.textContent = err.message;
    errBox.style.display = "block";
  } finally {
    btn.disabled = false;
    btn.textContent = isEdit ? "Save Changes" : "Save to Board";
  }
}

async function deleteECalendarTask(eventId, title, taskMode) {
  if (!confirm(`Delete "${title}" from Dragon Touch?`)) return;
  const errBox = document.getElementById("ecal-error");
  errBox.style.display = "none";

  const task = (ecalData.tasks || []).find(t => t.eventId === eventId && Number(t.taskMode) === Number(taskMode));
  const params = new URLSearchParams({
    delete_method: "2",
    task_mode: String(Number(taskMode || 0)),
  });
  if (task && Number(task.taskMode) === 1) {
    if (task.routineSourceEventId) params.set("routine_source_event_id", String(task.routineSourceEventId));
    if (task.routineInstanceDate) params.set("routine_instance_date", String(task.routineInstanceDate));
    if (task.version !== undefined && task.version !== null) params.set("version", String(task.version));
  }

  try {
    const res = await fetch(`/api/ecalendar/tasks/${encodeURIComponent(eventId)}?${params.toString()}`, {
      method: "DELETE",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete task");
    await loadECalendarChores();
  } catch (err) {
    errBox.textContent = `Could not delete task: ${err.message}`;
    errBox.style.display = "block";
  }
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

function renderTaskRow(t) {
  const isDone = t.completedStatus === 1;
  const isRoutine = Number(t.taskMode) === 1;
  const starBadge = t.starCount ? `<span class="badge star">★ ${t.starCount}</span>` : "";
  const memberBadges = (t.members || []).map(m =>
    `<span class="badge" style="border-left:3px solid ${escapeHtml(m.color)}">${escapeHtml(m.name)}</span>`
  ).join("");
  const subParts = [t.description, t.recurrence || (t.isAnyTime ? "Anytime" : "")].filter(Boolean);
  const safeTitle = (t.title || "").replace(/\\/g, "\\\\").replace(/'/g, "\\'");

  return `
    <li class="item ${isDone ? "checked" : ""}" style="${isRoutine ? "border-left:3px solid #38bdf8;" : ""}">
      <div class="item-main" onclick="toggleECalendarTask('${escapeHtml(t.eventId)}', ${Number(t.taskMode)})">
        <span class="check-circle">${isDone ? "✓" : "○"}</span>
        <div style="min-width:0">
          <div class="item-text">
            <span class="chore-title">${escapeHtml(t.title)}</span>${starBadge}${memberBadges}
          </div>
          ${subParts.length ? `<div class="time-label">${escapeHtml(subParts.join(" · "))}</div>` : ""}
        </div>
      </div>
      <div style="display:flex;gap:0.3rem;margin-left:0.5rem;flex-shrink:0">
        <button type="button" class="secondary small" title="Edit on Dragon Touch" style="padding:0.25rem 0.45rem;opacity:0.8" onclick="event.stopPropagation(); openECalTaskModal('${escapeHtml(t.eventId)}', ${Number(t.taskMode)})">✏️</button>
        <button type="button" class="secondary small" title="Delete from Dragon Touch" style="padding:0.25rem 0.45rem;opacity:0.75" onclick="event.stopPropagation(); deleteECalendarTask('${escapeHtml(t.eventId)}', '${escapeHtml(safeTitle)}', ${Number(t.taskMode)})">🗑️</button>
      </div>
    </li>
  `;
}

function renderSectionHeader(icon, title, doneCount, totalCount) {
  return `
    <li style="list-style:none; padding:0.75rem 0 0.35rem; margin-top:0.25rem; border-bottom:1px solid rgba(148,163,184,0.2); display:flex; justify-content:space-between; align-items:center;">
      <span style="font-weight:700; font-size:0.9rem; letter-spacing:0.02em;">${icon} ${escapeHtml(title)}</span>
      <span class="muted" style="font-size:0.8rem;">${doneCount}/${totalCount} done</span>
    </li>
  `;
}

function renderECalendarChores() {
  const tasks = ecalData.tasks || [];
  const members = ecalData.members || [];

  const memberTasks = selectedMemberId === "All"
    ? tasks
    : tasks.filter(t => (t.members || []).some(m => m.id === selectedMemberId));

  const routinesCount = memberTasks.filter(t => Number(t.taskMode) === 1).length;
  const choresCount = memberTasks.filter(t => Number(t.taskMode) !== 1).length;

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
    }),
    `<span style="width:100%; height:0; display:block;"></span>`,
    `<button type="button" class="chip ${selectedTaskType === "all" ? "active" : ""}" onclick="setTaskTypeFilter('all')">All Types (${memberTasks.length})</button>`,
    `<button type="button" class="chip ${selectedTaskType === "routines" ? "active" : ""}" onclick="setTaskTypeFilter('routines')">🔁 Routines (${routinesCount})</button>`,
    `<button type="button" class="chip ${selectedTaskType === "chores" ? "active" : ""}" onclick="setTaskTypeFilter('chores')">📋 Chores (${choresCount})</button>`,
  ].join("");
  document.getElementById("ecal-member-chips").innerHTML = chipHtml;

  const visible = memberTasks.filter(t => {
    const isRoutine = Number(t.taskMode) === 1;
    if (selectedTaskType === "routines") return isRoutine;
    if (selectedTaskType === "chores") return !isRoutine;
    return true;
  });

  const doneCount = visible.filter(t => t.completedStatus === 1).length;
  const earnedStars = visible.filter(t => t.completedStatus === 1).reduce((s, t) => s + (t.starCount || 0), 0);
  const totalStars = visible.reduce((s, t) => s + (t.starCount || 0), 0);
  document.getElementById("ecal-summary").textContent =
    `${doneCount} of ${visible.length} completed · ★ ${earnedStars} / ${totalStars} stars`;

  const ul = document.getElementById("ecal-task-list");
  if (visible.length === 0) {
    ul.innerHTML = `<li class="muted" style="padding:0.5rem 0">No tasks scheduled for this view.</li>`;
    return;
  }

  const routines = visible.filter(t => Number(t.taskMode) === 1);
  const chores = visible.filter(t => Number(t.taskMode) !== 1);
  const htmlParts = [];

  if (routines.length > 0) {
    const byPeriod = new Map();
    routines.forEach(t => {
      const pKey = Number(t.routinePeriod || 0);
      if (!byPeriod.has(pKey)) byPeriod.set(pKey, []);
      byPeriod.get(pKey).push(t);
    });

    const sortedPeriods = Array.from(byPeriod.keys()).sort(
      (a, b) => getRoutineMeta(a).order - getRoutineMeta(b).order
    );

    sortedPeriods.forEach(pKey => {
      const meta = getRoutineMeta(pKey);
      const group = byPeriod.get(pKey).slice().sort((a, b) => a.completedStatus - b.completedStatus);
      const gDone = group.filter(t => t.completedStatus === 1).length;
      htmlParts.push(renderSectionHeader(meta.icon, meta.label, gDone, group.length));
      htmlParts.push(...group.map(renderTaskRow));
    });
  }

  if (chores.length > 0) {
    const sortedChores = chores.slice().sort((a, b) => a.completedStatus - b.completedStatus);
    const cDone = sortedChores.filter(t => t.completedStatus === 1).length;
    htmlParts.push(renderSectionHeader("📋", "Chores", cDone, sortedChores.length));
    htmlParts.push(...sortedChores.map(renderTaskRow));
  }

  ul.innerHTML = htmlParts.join("");
}

async function toggleECalendarTask(eventId, taskMode) {
  const task = (ecalData.tasks || []).find(t => t.eventId === eventId && Number(t.taskMode) === Number(taskMode));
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
