const CATEGORIES = [
  "Produce",
  "Bakery",
  "Meat & Deli",
  "Dairy & Chilled",
  "Frozen",
  "Pantry",
  "Breakfast, Snacks & Drinks",
  "Household & Cleaning",
  "Personal Care & Pharmacy"
];

const STORES = [
  "Woolworths",
  "Coles",
  "Aldi",
  "Big W",
  "Butcher",
  "Any",
  "Other"
];

const SORT_MODES = ["aisle-desc", "aisle-asc", "category"];
const SORT_LABELS = {
  "aisle-desc": "Sort: 11→1",
  "aisle-asc": "Sort: 1→11",
  "category": "Sort: Category"
};

const BEFORE_AISLE_11 = ["Frozen", "Dairy & Chilled"];
const AFTER_AISLE_1 = ["B/WALL", "Meat & Deli", "Produce", "Bakery"];

let allGroceries = [];
let todayItems = [];
let selectedStore = "All";
let sortMode = localStorage.getItem("dragon_sort_mode") || "aisle-desc";
let todayNewestFirst = true;
let lastCheckedId = null;

function extractAisleNumber(label) {
  const m = label.match(/^aisle\s*(\d+)/i) || label.match(/^(\d+)/);
  return m ? Number(m[1]) : null;
}

function getGroupRank(label, descending) {
  const num = extractAisleNumber(label);
  if (descending) {
    const preIdx = BEFORE_AISLE_11.indexOf(label);
    if (preIdx !== -1) return [0, preIdx];
    if (num !== null) return [1, -num];
    const postIdx = AFTER_AISLE_1.indexOf(label);
    if (postIdx !== -1) return [2, postIdx];
    const catIdx = CATEGORIES.indexOf(label);
    return [3, catIdx !== -1 ? catIdx : 999];
  } else {
    if (num !== null) return [0, num];
    const catIdx = CATEGORIES.indexOf(label);
    if (catIdx !== -1) return [1, catIdx];
    return [2, 999];
  }
}

function compareGroups(a, b, descending) {
  const [gA, oA] = getGroupRank(a, descending);
  const [gB, oB] = getGroupRank(b, descending);
  if (gA !== gB) return gA - gB;
  if (oA !== oB) return oA - oB;
  return a.localeCompare(b);
}

function populateSelects() {
  const catOpts = CATEGORIES.map(c => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  document.getElementById("g-cat").innerHTML = catOpts;
  document.getElementById("edit-cat").innerHTML = catOpts;

  const storeOpts = STORES.map(s => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join("");
  document.getElementById("g-store").innerHTML = storeOpts;
  document.getElementById("edit-store").innerHTML = storeOpts;

  const grid = document.getElementById("aisle-quick-grid");
  const numBtns = Array.from({ length: 11 }, (_, i) => i + 1)
    .map(n => `<button type="button" class="secondary" onclick="pickQuickAisle('Aisle ${n}')">${n}</button>`)
    .join("");
  grid.innerHTML = numBtns + `<button type="button" class="secondary" onclick="pickQuickAisle('B/WALL')">B/WALL</button>`;

  document.getElementById("group-mode-btn").textContent = SORT_LABELS[sortMode] || "Sort: 11→1";
}

async function loadGroceries() {
  const [allRes, todayRes] = await Promise.all([
    fetch("/api/groceries", { cache: "no-store" }),
    fetch("/api/groceries/today", { cache: "no-store" })
  ]);
  allGroceries = await allRes.json();
  todayItems = await todayRes.json();
  document.getElementById("today-count").textContent = todayItems.length;
  renderGroceries();
  if (document.getElementById("today-modal").classList.contains("open")) {
    renderTodayList();
  }
}

function clearRegularsSearch() {
  const input = document.getElementById("regulars-search");
  input.value = "";
  renderGroceries();
  input.focus();
}

function setStoreFilter(store) {
  selectedStore = store;
  renderGroceries();
}

function toggleGroupMode() {
  const nextIdx = (SORT_MODES.indexOf(sortMode) + 1) % SORT_MODES.length;
  sortMode = SORT_MODES[nextIdx];
  localStorage.setItem("dragon_sort_mode", sortMode);
  document.getElementById("group-mode-btn").textContent = SORT_LABELS[sortMode];
  renderGroceries();
}

function renderStoreChips(activeItems) {
  const counts = { All: activeItems.length };
  for (const s of STORES) counts[s] = 0;
  for (const item of activeItems) {
    const s = item.store || "Any";
    counts[s] = (counts[s] || 0) + 1;
  }

  const chipOrder = ["All", ...STORES.filter(s => counts[s] > 0 || s === selectedStore)];
  document.getElementById("store-chips").innerHTML = chipOrder.map(s => `
    <button type="button" class="chip ${selectedStore === s ? "active" : ""}" onclick="setStoreFilter('${escapeHtml(s)}')">
      ${escapeHtml(s)} (${counts[s] || 0})
    </button>
  `).join("");

  const hasAny = (counts["Any"] || 0) > 0;
  const showIncludeAny = hasAny && selectedStore !== "All" && selectedStore !== "Any";
  document.getElementById("include-any-wrap").style.display = showIncludeAny ? "flex" : "none";
}

function renderItemRow(item, showCategoryBadge) {
  const qtyPrefix = item.quantity && item.quantity !== "1"
    ? `<strong>${escapeHtml(item.quantity)}×</strong> `
    : "";
  const storeBadge = item.store && item.store !== "Any" && selectedStore === "All"
    ? `<span class="badge store">${escapeHtml(item.store)}</span>`
    : "";
  const catBadge = showCategoryBadge
    ? `<span class="badge">${escapeHtml(item.category)}</span>`
    : "";
  const aisleLabel = item.aisle ? item.aisle : "+ Aisle";
  const aisleBtn = !item.is_checked
    ? `<button type="button" class="aisle-btn ${item.aisle ? "set" : ""}" onclick="openAisleModal(${item.id})">${escapeHtml(aisleLabel)}</button>`
    : `<button type="button" class="pantry-btn ${item.in_pantry ? "set" : ""}" title="Toggle In Pantry" onclick="togglePantry(${item.id})">${item.in_pantry ? "✓ Pantry" : "+ Pantry"}</button>`;
  const photoBtn = item.image_path
    ? `<button type="button" class="icon-btn" title="View photo" onclick="openPhotoModal(${item.id})">📷</button>`
    : "";
  const circle = item.is_checked ? "+" : "○";
  return `
    <li class="item ${item.is_checked ? "checked" : ""}">
      <div class="item-main" onclick="toggleGrocery(${item.id})">
        <span class="check-circle">${circle}</span>
        <span class="item-text">${qtyPrefix}${escapeHtml(item.item_name)}${storeBadge}${catBadge}</span>
      </div>
      <div class="item-actions">
        ${aisleBtn}
        ${photoBtn}
        <button type="button" class="icon-btn" title="Edit item" onclick="openEditModal(${item.id})">✎</button>
      </div>
    </li>
  `;
}

function renderGroceries() {
  const active = allGroceries.filter(i => !i.is_checked);
  const checked = allGroceries.filter(i => i.is_checked);
  const includeAny = document.getElementById("include-any").checked;
  const rawQuery = document.getElementById("regulars-search").value;
  const query = rawQuery.trim().toLowerCase();

  document.getElementById("regulars-clear-btn").classList.toggle("visible", rawQuery.length > 0);
  renderStoreChips(active);

  const visibleActive = active.filter(i => {
    const s = i.store || "Any";
    if (selectedStore === "All") return true;
    if (s === selectedStore) return true;
    if (includeAny && selectedStore !== "Any" && s === "Any") return true;
    return false;
  });

  document.getElementById("active-count").textContent = visibleActive.length;
  document.getElementById("checked-count").textContent = checked.length;

  const activeBox = document.getElementById("active-list");
  if (visibleActive.length === 0) {
    activeBox.innerHTML = `<p class="muted">No items to buy for this filter.</p>`;
  } else {
    const useAisles = sortMode !== "category";
    const descending = sortMode === "aisle-desc";
    const grouped = {};
    for (const item of visibleActive) {
      const key = useAisles && item.aisle && item.aisle.trim()
        ? item.aisle.trim()
        : (item.category || "Pantry");
      (grouped[key] ||= []).push(item);
    }
    const orderedKeys = useAisles
      ? Object.keys(grouped).sort((a, b) => compareGroups(a, b, descending))
      : [
          ...CATEGORIES.filter(c => grouped[c]),
          ...Object.keys(grouped).filter(c => !CATEGORIES.includes(c)).sort()
        ];
    activeBox.innerHTML = orderedKeys.map(key => {
      const isNumbered = useAisles && (extractAisleNumber(key) !== null || key === "B/WALL");
      return `
        <div class="aisle-header ${isNumbered ? "numbered" : ""}">
          <span>${escapeHtml(key)}</span>
          <span>${grouped[key].length}</span>
        </div>
        <ul>${grouped[key].map(i => renderItemRow(i, false)).join("")}</ul>
      `;
    }).join("");
  }

  const filtered = query
    ? checked.filter(i =>
        i.item_name.toLowerCase().includes(query) ||
        i.category.toLowerCase().includes(query) ||
        (i.store || "").toLowerCase().includes(query) ||
        (i.aisle || "").toLowerCase().includes(query)
      )
    : checked;
  const regUl = document.getElementById("regulars-list");
  regUl.innerHTML = filtered.length
    ? filtered.map(i => renderItemRow(i, true)).join("")
    : `<li class="muted" style="padding:0.5rem 0">No matching regulars found.</li>`;
}

async function togglePantry(id) {
  await fetch(`/api/groceries/${id}/pantry`, { method: "PATCH" });
  loadGroceries();
}

function openAisleModal(id) {
  const item = allGroceries.find(i => i.id === id);
  if (!item) return;
  document.getElementById("aisle-item-id").value = item.id;
  document.getElementById("aisle-modal-title").textContent = `Aisle for ${item.item_name}`;
  document.getElementById("aisle-custom-input").value = item.aisle || "";
  document.getElementById("aisle-modal").classList.add("open");
}

function closeAisleModal() { document.getElementById("aisle-modal").classList.remove("open"); }

async function pickQuickAisle(value) {
  const id = Number(document.getElementById("aisle-item-id").value);
  await fetch(`/api/groceries/${id}/aisle`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ aisle: value })
  });
  closeAisleModal();
  loadGroceries();
}

function saveQuickAisle() { pickQuickAisle(document.getElementById("aisle-custom-input").value.trim() || null); }
function clearQuickAisle() { pickQuickAisle(null); }

function showUndoToast(item) {
  lastCheckedId = item.id;
  showToast(`Ticked off "${item.item_name}"`, true);
}

async function undoLastCheck() {
  if (!lastCheckedId) return;
  const id = lastCheckedId;
  lastCheckedId = null;
  document.getElementById("undo-toast").classList.remove("show");
  await fetch(`/api/groceries/${id}/toggle`, { method: "PATCH" });
  loadGroceries();
}

async function addGrocery() {
  const nameEl = document.getElementById("g-name");
  const qtyEl = document.getElementById("g-qty");
  const aisleEl = document.getElementById("g-aisle");
  const catEl = document.getElementById("g-cat");
  const storeEl = document.getElementById("g-store");
  if (!nameEl.value.trim()) return;
  await fetch("/api/groceries", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      item_name: nameEl.value.trim(),
      quantity: qtyEl.value.trim() || "1",
      aisle: aisleEl.value.trim() || null,
      category: catEl.value,
      store: storeEl.value
    })
  });
  nameEl.value = "";
  qtyEl.value = "1";
  aisleEl.value = "";
  loadGroceries();
}

async function toggleGrocery(id, fromTodayModal = false) {
  const res = await fetch(`/api/groceries/${id}/toggle`, { method: "PATCH" });
  const updated = await res.json();
  if (updated.is_checked === 1 && !fromTodayModal) showUndoToast(updated);
  loadGroceries();
}

async function openTodayModal() {
  document.getElementById("today-date").textContent = new Date().toLocaleDateString([], {
    weekday: "long", day: "numeric", month: "long"
  });
  const res = await fetch("/api/groceries/today", { cache: "no-store" });
  todayItems = await res.json();
  document.getElementById("today-count").textContent = todayItems.length;
  renderTodayList();
  document.getElementById("today-modal").classList.add("open");
}

function closeTodayModal() { document.getElementById("today-modal").classList.remove("open"); }

function toggleTodayOrder() {
  todayNewestFirst = !todayNewestFirst;
  document.getElementById("today-order-btn").textContent = todayNewestFirst ? "Newest first" : "Oldest first";
  renderTodayList();
}

function renderTodayList() {
  const ul = document.getElementById("today-list");
  if (todayItems.length === 0) {
    ul.innerHTML = `<li class="muted" style="padding:0.5rem 0">No items ticked off yet today.</li>`;
    return;
  }
  const numbered = todayItems.map((item, idx) => ({ ...item, order: idx + 1 }));
  const ordered = todayNewestFirst ? numbered.slice().reverse() : numbered;

  ul.innerHTML = ordered.map(item => {
    const qtyPrefix = item.quantity && item.quantity !== "1" ? `<strong>${escapeHtml(item.quantity)}×</strong> ` : "";
    const storeBadge = item.store && item.store !== "Any" ? `<span class="badge store">${escapeHtml(item.store)}</span>` : "";
    const loc = item.aisle ? `${item.aisle} · ${item.category}` : item.category;
    return `
      <li class="item">
        <div style="display:flex;align-items:center;min-width:0;flex:1">
          <span class="order-num">#${item.order}</span>
          <div style="min-width:0">
            <div class="item-text">${qtyPrefix}${escapeHtml(item.item_name)}${storeBadge}</div>
            <div class="time-label">${escapeHtml(formatTime(item.checked_at))} · ${escapeHtml(loc)}</div>
          </div>
        </div>
        <button type="button" class="secondary small" onclick="toggleGrocery(${item.id}, true)">Undo</button>
      </li>
    `;
  }).join("");
}

function openEditModal(id) {
  const item = allGroceries.find(i => i.id === id);
  if (!item) return;
  document.getElementById("edit-id").value = item.id;
  document.getElementById("edit-name").value = item.item_name;
  document.getElementById("edit-qty").value = item.quantity;
  document.getElementById("edit-aisle").value = item.aisle || "";
  document.getElementById("edit-cat").value = CATEGORIES.includes(item.category) ? item.category : "Pantry";
  document.getElementById("edit-store").value = STORES.includes(item.store) ? item.store : "Woolworths";
  document.getElementById("edit-img-input").value = "";

  const preview = document.getElementById("edit-img-preview");
  const removeBtn = document.getElementById("edit-img-remove");
  if (item.image_path) {
    preview.src = item.image_path;
    preview.style.display = "block";
    removeBtn.style.display = "inline-block";
  } else {
    preview.style.display = "none";
    removeBtn.style.display = "none";
  }
  document.getElementById("edit-modal").classList.add("open");
}

function closeEditModal() { document.getElementById("edit-modal").classList.remove("open"); }

async function saveEdit() {
  const id = Number(document.getElementById("edit-id").value);
  const name = document.getElementById("edit-name").value.trim();
  const qty = document.getElementById("edit-qty").value.trim() || "1";
  const aisle = document.getElementById("edit-aisle").value.trim() || null;
  const cat = document.getElementById("edit-cat").value;
  const store = document.getElementById("edit-store").value;
  if (!name) return;

  await fetch(`/api/groceries/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ item_name: name, quantity: qty, aisle: aisle, category: cat, store: store })
  });

  const fileInput = document.getElementById("edit-img-input");
  if (fileInput.files.length > 0) {
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    await fetch(`/api/groceries/${id}/image`, { method: "POST", body: formData });
  }

  closeEditModal();
  loadGroceries();
}

async function removeItemImage() {
  const id = Number(document.getElementById("edit-id").value);
  await fetch(`/api/groceries/${id}/image`, { method: "DELETE" });
  document.getElementById("edit-img-preview").style.display = "none";
  document.getElementById("edit-img-remove").style.display = "none";
  loadGroceries();
}

async function deleteItem() {
  const id = Number(document.getElementById("edit-id").value);
  if (!confirm("Permanently delete this item?")) return;
  await fetch(`/api/groceries/${id}`, { method: "DELETE" });
  closeEditModal();
  loadGroceries();
}

function openPhotoModal(id) {
  const item = allGroceries.find(i => i.id === id);
  if (!item || !item.image_path) return;
  document.getElementById("photo-modal-img").src = item.image_path;
  document.getElementById("photo-modal-caption").textContent = item.item_name;
  document.getElementById("photo-modal").classList.add("open");
}

function closePhotoModal() { document.getElementById("photo-modal").classList.remove("open"); }
