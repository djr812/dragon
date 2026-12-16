let cleaningTasks = [];
let cleaningMembers = [];
let selectedCleaningRoom = "All";
let selectedCleaningFreq = "All";

const CLEANING_FREQS = ["daily", "weekly", "fortnightly", "monthly", "seasonal"];
const DEFAULT_ROOMS = [
  "Kitchen",
  "Bathroom",
  "Ensuite",
  "Lounge Room",
  "Laundry",
  "Main Bedroom",
  "Bedrooms",
  "Hallway & Entry",
  "Home Bar / Patio",
  "Yard & Bins"
];

function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

async function ensureCleaningMembers() {
  if (cleaningMembers.length > 0) return;
  if (typeof ecalData !== "undefined" && Array.isArray(ecalData.members) && ecalData.members.length > 0) {
    cleaningMembers = ecalData.members;
    populateMemberSelect();
    return;
  }
  try {
    const res = await fetch("/api/ecalendar/tasks", { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data.members)) {
        cleaningMembers = data.members;
        populateMemberSelect();
      }
    }
  } catch (_) {
    // Non-fatal: dropdown falls back to Default
  }
}

function populateMemberSelect() {
  const sel = document.getElementById("cl-member");
  if (!sel) return;
  const current = sel.value;
  sel.innerHTML = `<option value="">Default (First Member)</option>` +
    cleaningMembers.map(m =>
      `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}</option>`
    ).join("");
  if (current) sel.value = current;
}

async function loadCleaningTasks() {
  const errBox = document.getElementById("cleaning-error");
  errBox.style.display = "none";
  document.getElementById("cleaning-list").innerHTML = `<p class="muted">Loading cleaning planner...</p>`;

  try {
    const [res] = await Promise.all([
      fetch("/api/cleaning", { cache: "no-store" }),
      ensureCleaningMembers()
    ]);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load cleaning tasks");
    cleaningTasks = Array.isArray(data) ? data : [];
    populateRoomDatalist();
    populateMemberSelect();
    renderCleaningTasks();
  } catch (err) {
    errBox.textContent = `Could not load cleaning planner: ${err.message}`;
    errBox.style.display = "block";
    document.getElementById("cleaning-list").innerHTML = "";
  }
}

function populateRoomDatalist() {
  const existing = cleaningTasks.map(t => (t.room || "").trim()).filter(Boolean);
  const uniqueRooms = Array.from(new Set([...DEFAULT_ROOMS, ...existing])).sort((a, b) =>
    a.localeCompare(b)
  );
  const dl = document.getElementById("cleaning-room-suggestions");
  if (dl) {
    dl.innerHTML = uniqueRooms.map(r => `<option value="${escapeHtml(r)}"></option>`).join("");
  }
}

function setCleaningRoom(room) {
  selectedCleaningRoom = room;
  renderCleaningTasks();
}

function setCleaningFreq(freq) {
  selectedCleaningFreq = freq;
  renderCleaningTasks();
}

function renderCleaningTasks() {
  const rooms = Array.from(new Set(cleaningTasks.map(t => t.room))).sort((a, b) => a.localeCompare(b));
  if (selectedCleaningRoom !== "All" && !rooms.includes(selectedCleaningRoom)) {
    selectedCleaningRoom = "All";
  }

  const roomCounts = { All: cleaningTasks.length };
  for (const t of cleaningTasks) {
    roomCounts[t.room] = (roomCounts[t.room] || 0) + 1;
  }
  document.getElementById("cleaning-room-chips").innerHTML = ["All", ...rooms]
    .map(r => `
      <button type="button" class="chip ${selectedCleaningRoom === r ? "active" : ""}" onclick="setCleaningRoom('${escapeHtml(r)}')">
        ${escapeHtml(r)} (${roomCounts[r] || 0})
      </button>
    `)
    .join("");

  document.getElementById("cleaning-freq-chips").innerHTML = ["All", ...CLEANING_FREQS]
    .map(f => `
      <button type="button" class="chip ${selectedCleaningFreq === f ? "active" : ""}" onclick="setCleaningFreq('${escapeHtml(f)}')">
        ${f === "All" ? "All Frequencies" : escapeHtml(capitalize(f))}
      </button>
    `)
    .join("");

  const visible = cleaningTasks.filter(t => {
    if (selectedCleaningRoom !== "All" && t.room !== selectedCleaningRoom) return false;
    if (selectedCleaningFreq !== "All" && t.frequency !== selectedCleaningFreq) return false;
    return true;
  });

  const activeCount = visible.filter(t => t.is_active === 1).length;
  const syncedCount = visible.filter(t => Boolean(t.ecalendar_event_id)).length;
  document.getElementById("cleaning-count").textContent = `${activeCount}/${visible.length} active · ${syncedCount} on board`;

  const container = document.getElementById("cleaning-list");
  if (visible.length === 0) {
    container.innerHTML = `
      <p class="muted">
        ${cleaningTasks.length === 0
          ? 'No cleaning chores yet. Tap "+ Add Chore" to add a custom chore, or we can seed your planner from your book photos.'
          : "No chores match this room/frequency filter."}
      </p>
    `;
    return;
  }

  const memberMap = {};
  for (const m of cleaningMembers) memberMap[m.id] = m;

  const byRoom = {};
  for (const t of visible) {
    (byRoom[t.room] ||= []).push(t);
  }

  const html = Object.keys(byRoom)
    .sort((a, b) => a.localeCompare(b))
    .map(room => {
      const roomTasks = byRoom[room];
      const byParent = {};
      for (const t of roomTasks) {
        const pKey = (t.parent_task || "").trim() || "_general";
        (byParent[pKey] ||= []).push(t);
      }

      const parentBlocks = Object.keys(byParent)
        .sort((a, b) => (a === "_general" ? -1 : b === "_general" ? 1 : a.localeCompare(b)))
        .map(pKey => {
          const heading = pKey === "_general"
            ? ""
            : `<div class="time-label" style="margin:0.5rem 0 0.15rem;font-weight:600;color:#cbd5e1">${escapeHtml(pKey)}</div>`;
          const rows = byParent[pKey].map(t => {
            const isActive = t.is_active === 1;
            const isSynced = Boolean(t.ecalendar_event_id);
            const todayIso = new Date().toLocaleDateString("en-CA");
            const isDeferred = Boolean(t.deferred_until && t.deferred_until > todayIso);
            let deferBadge = "";
            if (isDeferred) {
              const [dy, dm, dd] = t.deferred_until.split("-").map(Number);
              const dLabel = new Date(dy, dm - 1, dd).toLocaleDateString("en-AU", { weekday: "short", day: "numeric", month: "short" });
              deferBadge = `<span class="badge" style="background:#92400e;color:#fef3c7">⏭️ Deferred until ${escapeHtml(dLabel)}</span>`;
            }
            const starBadge = t.stars ? `<span class="badge star">★ ${t.stars}</span>` : "";
            const freqBadge = `<span class="badge">${escapeHtml(capitalize(t.frequency))}</span>`;
            const assigned = t.assigned_member_id ? memberMap[t.assigned_member_id] : null;
            const memberBadge = assigned
              ? `<span class="badge" style="border-left:3px solid ${escapeHtml(assigned.color)}">${escapeHtml(assigned.name)}</span>`
              : "";
            const syncBtn = isSynced
              ? `<button type="button" class="pantry-btn set" title="Synced to Dragon Touch — tap to remove from board" onclick="unsyncCleaningTask(${t.id})">✓ On Board</button>`
              : `<button type="button" class="aisle-btn" title="Push to Dragon Touch wall board" onclick="pushCleaningTask(${t.id})">↑ Board</button>`;
            const toggleBtn = `<button type="button" class="pantry-btn ${isActive ? "set" : ""}" onclick="toggleCleaningTask(${t.id})">${isActive ? "✓ Active" : "Paused"}</button>`;
            return `
              <li class="item ${isActive ? "" : "checked"}" style="${isDeferred ? "opacity:0.72" : ""}">
                <div class="item-main" onclick="openCleaningModal(${t.id})">
                  <span class="item-text">${escapeHtml(t.title)}${deferBadge}${starBadge}${freqBadge}${memberBadge}</span>
                </div>
                <div class="item-actions">
                  ${syncBtn}
                  ${toggleBtn}
                  <button type="button" class="icon-btn" title="Edit chore" onclick="openCleaningModal(${t.id})">✎</button>
                </div>
              </li>
            `;
          }).join("");
          return `${heading}<ul>${rows}</ul>`;
        })
        .join("");

      return `
        <div class="aisle-header numbered">
          <span>${escapeHtml(room)}</span>
          <span>${roomTasks.length}</span>
        </div>
        ${parentBlocks}
      `;
    })
    .join("");

  container.innerHTML = html;
}

async function pushCleaningTask(id) {
  const errBox = document.getElementById("cleaning-error");
  errBox.style.display = "none";
  const task = cleaningTasks.find(t => t.id === id);
  try {
    const res = await fetch(`/api/cleaning/${id}/push`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({})
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to push chore to board");
    showToast(`Pushed "${task ? task.title : "chore"}" to wall board`, false);
    loadCleaningTasks();
  } catch (err) {
    errBox.textContent = `Could not push to Dragon Touch: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function unsyncCleaningTask(id) {
  const task = cleaningTasks.find(t => t.id === id);
  const label = task ? task.title : "this chore";
  if (!confirm(`Remove "${label}" from the Dragon Touch wall board? (It will stay in your Cleaning Planner.)`)) return;

  const errBox = document.getElementById("cleaning-error");
  errBox.style.display = "none";
  try {
    const res = await fetch(`/api/cleaning/${id}/unsync`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to remove chore from board");
    showToast(`Removed "${label}" from wall board`, false);
    loadCleaningTasks();
  } catch (err) {
    errBox.textContent = `Could not remove from Dragon Touch: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function toggleCleaningTask(id) {
  await fetch(`/api/cleaning/${id}/toggle`, { method: "PATCH" });
  loadCleaningTasks();
}

function openCleaningModal(id = null) {
  const errBox = document.getElementById("cleaning-modal-error");
  errBox.style.display = "none";
  const delBtn = document.getElementById("cl-delete-btn");
  populateMemberSelect();

  if (id) {
    const task = cleaningTasks.find(t => t.id === id);
    if (!task) return;
    document.getElementById("cleaning-modal-title").textContent = "Edit Cleaning Chore";
    document.getElementById("cl-id").value = task.id;
    document.getElementById("cl-room").value = task.room;
    document.getElementById("cl-parent").value = task.parent_task || "";
    document.getElementById("cl-title").value = task.title;
    document.getElementById("cl-freq").value = CLEANING_FREQS.includes(task.frequency) ? task.frequency : "weekly";
    document.getElementById("cl-stars").value = task.stars ?? 1;
    document.getElementById("cl-member").value = task.assigned_member_id || "";
    document.getElementById("cl-active").checked = task.is_active === 1;
    delBtn.style.display = "inline-block";
  } else {
    document.getElementById("cleaning-modal-title").textContent = "Add Custom Chore";
    document.getElementById("cl-id").value = "";
    document.getElementById("cl-room").value = selectedCleaningRoom !== "All" ? selectedCleaningRoom : "";
    document.getElementById("cl-parent").value = "";
    document.getElementById("cl-title").value = "";
    document.getElementById("cl-freq").value = selectedCleaningFreq !== "All" ? selectedCleaningFreq : "weekly";
    document.getElementById("cl-stars").value = "1";
    document.getElementById("cl-member").value = "";
    document.getElementById("cl-active").checked = true;
    delBtn.style.display = "none";
  }

  document.getElementById("cleaning-modal").classList.add("open");
}

function closeCleaningModal() {
  document.getElementById("cleaning-modal").classList.remove("open");
}

async function saveCleaningTask() {
  const errBox = document.getElementById("cleaning-modal-error");
  errBox.style.display = "none";

  const id = document.getElementById("cl-id").value;
  const room = document.getElementById("cl-room").value.trim();
  const parent_task = document.getElementById("cl-parent").value.trim();
  const title = document.getElementById("cl-title").value.trim();
  const frequency = document.getElementById("cl-freq").value;
  const stars = Math.max(0, Number(document.getElementById("cl-stars").value) || 0);
  const assigned_member_id = document.getElementById("cl-member").value || null;
  const is_active = document.getElementById("cl-active").checked ? 1 : 0;

  if (!room || !title) {
    errBox.textContent = "Room and Chore Title are required.";
    errBox.style.display = "block";
    return;
  }

  const url = id ? `/api/cleaning/${id}` : "/api/cleaning";
  const method = id ? "PUT" : "POST";

  try {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ room, parent_task, title, frequency, stars, assigned_member_id, is_active })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save chore");
    closeCleaningModal();
    showToast(id ? `Updated "${title}"` : `Added "${title}"`, false);
    loadCleaningTasks();
  } catch (err) {
    errBox.textContent = `Could not save chore: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function deleteCleaningTask() {
  const id = document.getElementById("cl-id").value;
  const title = document.getElementById("cl-title").value.trim() || "this chore";
  if (!id || !confirm(`Permanently delete "${title}"?`)) return;

  const errBox = document.getElementById("cleaning-modal-error");
  errBox.style.display = "none";
  try {
    const res = await fetch(`/api/cleaning/${id}`, { method: "DELETE" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete chore");
    closeCleaningModal();
    loadCleaningTasks();
  } catch (err) {
    errBox.textContent = `Could not delete chore: ${err.message}`;
    errBox.style.display = "block";
  }
}
