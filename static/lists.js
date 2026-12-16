// =========================================================================
// Dragon Touch Lists Tab
// =========================================================================
let dtLists = [];
let activeListId = null;
let activeListItems = [];
let showGroceryListInLists = false;

function _escList(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

async function loadListsTab(preserveSelection = true) {
  const pillsEl = document.getElementById("lists-selector");
  const itemsEl = document.getElementById("lists-items-body");
  if (pillsEl) pillsEl.innerHTML = `<span class="muted">Syncing lists...</span>`;

  try {
    const res = await fetch(`/api/lists?include_grocery=${showGroceryListInLists ? "true" : "false"}`, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load lists");
    dtLists = data.lists || [];

    if (!dtLists.length) {
      activeListId = null;
      if (pillsEl) pillsEl.innerHTML = `<span class="muted">No lists found. Create one above!</span>`;
      if (itemsEl) itemsEl.innerHTML = "";
      _updateActiveListHeader();
      return;
    }

    if (!preserveSelection || !dtLists.some(l => l.listId === activeListId)) {
      activeListId = dtLists[0].listId;
    }

    renderListPills();
    await loadActiveListItems();
  } catch (err) {
    if (pillsEl) pillsEl.innerHTML = `<span class="muted">Error: ${_escList(err.message)}</span>`;
  }
}

function toggleShowGroceryList(checked) {
  showGroceryListInLists = Boolean(checked);
  loadListsTab(true);
}

function renderListPills() {
  const pillsEl = document.getElementById("lists-selector");
  if (!pillsEl) return;
  pillsEl.innerHTML = dtLists.map(lst => {
    const isActive = lst.listId === activeListId;
    const border = isActive ? `2px solid ${lst.listColor}` : `1px solid rgba(148,163,184,0.3)`;
    const bg = isActive ? `${lst.listColor}26` : "transparent";
    return `
      <button type="button"
        onclick="selectList('${_escList(lst.listId)}')"
        style="display:inline-flex;align-items:center;gap:0.4rem;padding:0.4rem 0.75rem;border-radius:999px;border:${border};background:${bg};color:inherit;cursor:pointer;font-weight:${isActive ? "600" : "400"}">
        <span style="width:9px;height:9px;border-radius:50%;background:${_escList(lst.listColor)};display:inline-block"></span>
        <span>${_escList(lst.listName)}</span>
        <span class="muted" style="font-size:0.78rem">(${lst.listCount})</span>
      </button>
    `;
  }).join("");
  _updateActiveListHeader();
}

function _updateActiveListHeader() {
  const titleEl = document.getElementById("active-list-title");
  const actionsEl = document.getElementById("active-list-actions");
  const formEl = document.getElementById("add-list-item-form");
  const lst = dtLists.find(l => l.listId === activeListId);

  if (!lst) {
    if (titleEl) titleEl.textContent = "Select a List";
    if (actionsEl) actionsEl.innerHTML = "";
    if (formEl) formEl.style.display = "none";
    return;
  }

  if (titleEl) {
    titleEl.innerHTML = `<span style="display:inline-block;width:11px;height:11px;border-radius:50%;background:${_escList(lst.listColor)};margin-right:0.45rem"></span>${_escList(lst.listName)}`;
  }
  if (formEl) formEl.style.display = "flex";
  if (actionsEl) {
    actionsEl.innerHTML = `
      <button type="button" class="secondary small" onclick="promptEditActiveList()">Rename</button>
      ${lst.canDelete ? `<button type="button" class="secondary small" onclick="confirmDeleteActiveList()">Delete List</button>` : ""}
    `;
  }
}

async function selectList(listId) {
  activeListId = listId;
  renderListPills();
  await loadActiveListItems();
}

async function loadActiveListItems() {
  const itemsEl = document.getElementById("lists-items-body");
  if (!activeListId || !itemsEl) return;
  itemsEl.innerHTML = `<p class="muted" style="margin:0">Loading items...</p>`;

  try {
    const res = await fetch(`/api/lists/${encodeURIComponent(activeListId)}/items`, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load items");
    activeListItems = data.items || [];
    renderActiveListItems();
  } catch (err) {
    itemsEl.innerHTML = `<p class="muted" style="margin:0">Error: ${_escList(err.message)}</p>`;
  }
}

function renderActiveListItems() {
  const itemsEl = document.getElementById("lists-items-body");
  if (!itemsEl) return;

  if (!activeListItems.length) {
    itemsEl.innerHTML = `<p class="muted" style="margin:0">This list is empty. Add your first item above.</p>`;
    return;
  }

  const todo = activeListItems.filter(i => !i.isCompleted);
  const done = activeListItems.filter(i => i.isCompleted);

  const renderRow = (item) => `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:0.6rem;padding:0.5rem 0;border-bottom:1px solid rgba(148,163,184,0.14);opacity:${item.isCompleted ? "0.6" : "1"}">
      <label style="display:flex;align-items:center;gap:0.6rem;flex:1;cursor:pointer;margin:0">
        <input type="checkbox" ${item.isCompleted ? "checked" : ""} onchange="toggleListItem('${_escList(item.itemId)}', this.checked)" />
        <span style="${item.isCompleted ? "text-decoration:line-through;" : ""}">${_escList(item.title)}</span>
      </label>
      <div style="display:flex;gap:0.35rem">
        <button type="button" class="secondary small" onclick="promptEditListItem('${_escList(item.itemId)}')">Edit</button>
        <button type="button" class="secondary small" onclick="deleteListItem('${_escList(item.itemId)}')">✕</button>
      </div>
    </div>
  `;

  let html = todo.length
    ? todo.map(renderRow).join("")
    : `<p class="muted" style="margin:0 0 0.6rem 0">All items completed!</p>`;

  if (done.length) {
    html += `
      <details style="margin-top:0.75rem">
        <summary class="muted" style="cursor:pointer;font-size:0.85rem;margin-bottom:0.35rem">Completed (${done.length})</summary>
        ${done.map(renderRow).join("")}
      </details>
    `;
  }

  itemsEl.innerHTML = html;
}

async function addNewListItem(event) {
  event.preventDefault();
  const input = document.getElementById("new-list-item-input");
  const title = (input?.value || "").trim();
  if (!title || !activeListId) return;

  try {
    const res = await fetch(`/api/lists/${encodeURIComponent(activeListId)}/items`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to add item");
    input.value = "";
    await loadListsTab(true);
  } catch (err) {
    alert(`Could not add item: ${err.message}`);
  }
}

async function toggleListItem(itemId, isCompleted) {
  try {
    const res = await fetch(`/api/lists/items/${encodeURIComponent(itemId)}/completion`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ isCompleted }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to update item");
    await loadListsTab(true);
  } catch (err) {
    alert(`Could not update item: ${err.message}`);
    await loadActiveListItems();
  }
}

async function promptEditListItem(itemId) {
  const item = activeListItems.find(i => i.itemId === itemId);
  if (!item) return;
  const nextTitle = prompt("Edit item:", item.title);
  if (nextTitle === null || !nextTitle.trim() || nextTitle.trim() === item.title) return;

  try {
    const res = await fetch(`/api/lists/items/${encodeURIComponent(itemId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: nextTitle.trim(), content: item.content || "" }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to edit item");
    await loadActiveListItems();
  } catch (err) {
    alert(`Could not edit item: ${err.message}`);
  }
}

async function deleteListItem(itemId) {
  try {
    const res = await fetch(`/api/lists/items/${encodeURIComponent(itemId)}`, {
      method: "DELETE",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete item");
    await loadListsTab(true);
  } catch (err) {
    alert(`Could not delete item: ${err.message}`);
  }
}

async function promptCreateList() {
  const name = prompt("New list name (e.g. Bunnings, Camping):");
  if (name === null || !name.trim()) return;
  const palette = ["#4DBAFD", "#17C096", "#E46E7A", "#F59E0B", "#8B5CF6", "#00A2FF"];
  const color = palette[dtLists.length % palette.length];

  try {
    const res = await fetch("/api/lists", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ listName: name.trim(), listColor: color }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to create list");
    await loadListsTab(false);
  } catch (err) {
    alert(`Could not create list: ${err.message}`);
  }
}

async function promptEditActiveList() {
  const lst = dtLists.find(l => l.listId === activeListId);
  if (!lst) return;
  const nextName = prompt("Rename list:", lst.listName);
  if (nextName === null || !nextName.trim() || nextName.trim() === lst.listName) return;

  try {
    const res = await fetch(`/api/lists/${encodeURIComponent(lst.listId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        listName: nextName.trim(),
        listColor: lst.listColor,
        listLogo: lst.listLogo,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to rename list");
    await loadListsTab(true);
  } catch (err) {
    alert(`Could not rename list: ${err.message}`);
  }
}

async function confirmDeleteActiveList() {
  const lst = dtLists.find(l => l.listId === activeListId);
  if (!lst || !lst.canDelete) return;
  if (!confirm(`Delete the "${lst.listName}" list and all of its items?`)) return;

  try {
    const res = await fetch(`/api/lists/${encodeURIComponent(lst.listId)}`, {
      method: "DELETE",
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete list");
    activeListId = null;
    await loadListsTab(false);
  } catch (err) {
    alert(`Could not delete list: ${err.message}`);
  }
}
