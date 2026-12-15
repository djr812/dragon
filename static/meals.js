let mealWeekOffset = 0;
let mealCategories = [];
let mealPlans = [];
let savedRecipes = [];
let shoppingPreviewItems = [];

function shiftMealWeek(deltaDays) {
  mealWeekOffset += deltaDays;
  loadMealsTab();
}

function resetMealWeek() {
  mealWeekOffset = 0;
  loadMealsTab();
}

async function loadMealsTab() {
  const startDate = getLocalDateStr(mealWeekOffset);
  const endDate = getLocalDateStr(mealWeekOffset + 6);
  document.getElementById("meal-week-label").textContent =
    mealWeekOffset === 0 ? "This Week" : `${formatDayHeading(startDate)}`;

  const errBox = document.getElementById("meals-error");
  errBox.style.display = "none";
  document.getElementById("meal-week-list").innerHTML =
    `<p class="muted">Syncing meals with Dragon Touch...</p>`;

  try {
    const [catsRes, plansRes, recipesRes] = await Promise.all([
      fetch("/api/meals/categories", { cache: "no-store" }),
      fetch(`/api/meals/plans?start_date=${encodeURIComponent(startDate)}&end_date=${encodeURIComponent(endDate)}`, { cache: "no-store" }),
      fetch("/api/recipes", { cache: "no-store" })
    ]);
    const [catsData, plansData, recipesData] = await Promise.all([
      catsRes.json(),
      plansRes.json(),
      recipesRes.json()
    ]);
    if (!catsRes.ok) throw new Error(catsData.detail || "Failed to load meal categories");
    if (!plansRes.ok) throw new Error(plansData.detail || "Failed to load meal plans");
    if (!recipesRes.ok) throw new Error(recipesData.detail || "Failed to load recipes");

    mealCategories = Array.isArray(catsData) ? catsData : [];
    mealPlans = Array.isArray(plansData) ? plansData : [];

    const flat = [];
    for (const grp of (Array.isArray(recipesData) ? recipesData : [])) {
      for (const r of (grp.recipes || [])) {
        flat.push(r);
      }
    }
    flat.sort((a, b) => (a.recipeName || "").localeCompare(b.recipeName || ""));
    savedRecipes = flat;

    renderMealWeek();
    renderRecipesList();
  } catch (err) {
    errBox.textContent = `Dragon Touch meals sync error: ${err.message}`;
    errBox.style.display = "block";
    document.getElementById("meal-week-list").innerHTML = "";
  }
}

function renderMealWeek() {
  const todayStr = getLocalDateStr(0);
  const byDate = {};
  for (const p of mealPlans) {
    const d = (p.mealDateTime || "").slice(0, 10);
    if (!d) continue;
    (byDate[d] ||= []).push(p);
  }

  const daysHtml = [];
  for (let i = 0; i < 7; i++) {
    const dateStr = getLocalDateStr(mealWeekOffset + i);
    const isToday = dateStr === todayStr;
    const plans = byDate[dateStr] || [];

    const entriesHtml = plans.length
      ? plans.map(p => {
          const color = p.categoryColor || "#E264FF";
          const catName = p.categoryName || "Dinner";
          const name = (p.recipeName || "Untitled Meal").trim();
          const remark = (p.mealRemark || "").trim();
          const hasRecipe = Boolean(p.mealRecipeId);
          const clickAttr = hasRecipe ? `onclick="openRecipeModal('${escapeHtml(p.mealRecipeId)}')"` : "";
          const editBtn = hasRecipe
            ? `<button type="button" class="icon-btn" title="Edit recipe &amp; ingredients" onclick="openRecipeModal('${escapeHtml(p.mealRecipeId)}')">✎</button>`
            : "";
          return `
            <div class="meal-entry">
              <div class="meal-entry-info ${hasRecipe ? "clickable" : ""}" ${clickAttr}>
                <div class="meal-entry-name">
                  <span class="member-dot" style="background:${escapeHtml(color)}"></span>
                  <span>${escapeHtml(name)}</span>
                  <span class="badge">${escapeHtml(catName)}</span>
                </div>
                ${remark ? `<div class="time-label">${escapeHtml(remark)}</div>` : ""}
              </div>
              <div class="item-actions">
                ${editBtn}
                <button type="button" class="icon-btn" title="Remove meal" onclick="deleteMealPlan('${escapeHtml(p.mealPlanId)}', '${escapeHtml(name)}')">✕</button>
              </div>
            </div>
          `;
        }).join("")
      : `<div class="muted" style="font-size:0.85rem">Nothing planned yet.</div>`;

    daysHtml.push(`
      <div class="meal-day ${isToday ? "today" : ""}">
        <div class="meal-day-header">
          <div class="meal-day-title">
            <span>${escapeHtml(formatDayHeading(dateStr))}</span>
            ${isToday ? `<span class="today-tag">Today</span>` : ""}
          </div>
          <button type="button" class="secondary small" onclick="openMealPlanModal('${escapeHtml(dateStr)}')">+ Add</button>
        </div>
        ${entriesHtml}
      </div>
    `);
  }

  document.getElementById("meal-week-list").innerHTML = daysHtml.join("");
}

async function openShoppingGenModal() {
  const startDate = getLocalDateStr(mealWeekOffset);
  const endDate = getLocalDateStr(mealWeekOffset + 6);
  document.getElementById("shop-gen-subtitle").textContent =
    `${formatDayHeading(startDate)} – ${formatDayHeading(endDate)}`;

  const errBox = document.getElementById("shop-gen-error");
  errBox.style.display = "none";
  const bodyBox = document.getElementById("shop-gen-body");
  bodyBox.innerHTML = `<p class="muted">Checking planned recipes against your pantry...</p>`;
  document.getElementById("shop-gen-add-btn").disabled = true;
  document.getElementById("shopping-gen-modal").classList.add("open");

  try {
    const res = await fetch(
      `/api/meals/shopping-preview?start_date=${encodeURIComponent(startDate)}&end_date=${encodeURIComponent(endDate)}`,
      { cache: "no-store" }
    );
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to build shopping preview");

    shoppingPreviewItems = data.items || [];
    const meals = data.meals || [];

    if (meals.length === 0) {
      bodyBox.innerHTML = `<p class="muted">No meals planned for this week yet.</p>`;
      return;
    }

    if (shoppingPreviewItems.length === 0) {
      bodyBox.innerHTML = `<p class="muted">Planned meals found (${meals.length}), but none of their linked recipes have ingredients listed yet. Edit a recipe to add ingredients first.</p>`;
      return;
    }

    const statusOrder = { need_to_buy: 0, already_on_list: 1, in_pantry: 2 };
    shoppingPreviewItems.sort((a, b) => (statusOrder[a.status] ?? 9) - (statusOrder[b.status] ?? 9));

    bodyBox.innerHTML = shoppingPreviewItems.map((item, idx) => {
      const checked = item.status === "need_to_buy" ? "checked" : "";
      let badge = "";
      if (item.status === "in_pantry") {
        badge = `<span class="badge pantry">In Pantry</span>`;
      } else if (item.status === "already_on_list") {
        badge = `<span class="badge onlist">On To Buy</span>`;
      }
      const matchNote = item.matched_grocery_name
        ? ` · Matches: ${item.matched_grocery_name}`
        : "";
      return `
        <label class="shop-gen-row">
          <input type="checkbox" data-shop-idx="${idx}" ${checked} />
          <div style="min-width:0;flex:1">
            <div>${escapeHtml(item.ingredient)}${badge}</div>
            <div class="time-label">For: ${escapeHtml((item.meals || []).join(", "))}${escapeHtml(matchNote)}</div>
          </div>
        </label>
      `;
    }).join("");

    document.getElementById("shop-gen-add-btn").disabled = false;
  } catch (err) {
    errBox.textContent = `Could not generate list: ${err.message}`;
    errBox.style.display = "block";
    bodyBox.innerHTML = "";
  }
}

function closeShoppingGenModal() {
  document.getElementById("shopping-gen-modal").classList.remove("open");
}

async function submitShoppingGen() {
  const boxes = document.querySelectorAll("#shop-gen-body input[type='checkbox']:checked");
  const selected = [];
  boxes.forEach(cb => {
    const idx = Number(cb.getAttribute("data-shop-idx"));
    const item = shoppingPreviewItems[idx];
    if (item) {
      selected.push({
        item_name: item.ingredient,
        matched_grocery_id: item.matched_grocery_id || null
      });
    }
  });

  if (selected.length === 0) {
    closeShoppingGenModal();
    return;
  }

  const errBox = document.getElementById("shop-gen-error");
  errBox.style.display = "none";
  try {
    const res = await fetch("/api/meals/shopping-add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: selected })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to add items");
    closeShoppingGenModal();
    const total = (data.added || 0) + (data.reactivated || 0);
    showToast(`Added ${total} item${total === 1 ? "" : "s"} to To Buy`, false);
    loadGroceries();
  } catch (err) {
    errBox.textContent = `Could not add items: ${err.message}`;
    errBox.style.display = "block";
  }
}

function clearRecipeSearch() {
  const input = document.getElementById("recipes-search");
  input.value = "";
  renderRecipesList();
  input.focus();
}

function renderRecipesList() {
  const rawQuery = document.getElementById("recipes-search").value;
  const query = rawQuery.trim().toLowerCase();
  document.getElementById("recipes-clear-btn").classList.toggle("visible", rawQuery.length > 0);
  document.getElementById("recipes-count").textContent = savedRecipes.length;

  const filtered = query
    ? savedRecipes.filter(r =>
        (r.recipeName || "").toLowerCase().includes(query) ||
        (r.recipeDesc || "").toLowerCase().includes(query)
      )
    : savedRecipes;

  const ul = document.getElementById("recipes-list");
  if (filtered.length === 0) {
    ul.innerHTML = `<li class="muted" style="padding:0.5rem 0">No saved recipes found.</li>`;
    return;
  }

  ul.innerHTML = filtered.map(r => {
    const name = (r.recipeName || "Untitled").trim();
    const servingsBadge = r.servings ? `<span class="badge">${r.servings} srv</span>` : "";
    return `
      <li class="item">
        <div class="item-main" onclick="openRecipeModal('${escapeHtml(r.mealRecipeId)}')">
          <div style="min-width:0">
            <div class="item-text">${escapeHtml(name)}${servingsBadge}</div>
            ${r.recipeDesc ? `<div class="time-label">${escapeHtml(r.recipeDesc)}</div>` : ""}
          </div>
        </div>
        <div class="item-actions">
          <button type="button" class="secondary small" onclick="planFromRecipe('${escapeHtml(r.mealRecipeId)}')">+ Plan</button>
          <button type="button" class="icon-btn" title="Edit recipe" onclick="openRecipeModal('${escapeHtml(r.mealRecipeId)}')">✎</button>
        </div>
      </li>
    `;
  }).join("");
}

function planFromRecipe(mealRecipeId) {
  openMealPlanModal(getLocalDateStr(0));
  document.getElementById("mp-recipe-pick").value = String(mealRecipeId);
  onRecipePickChange();
}

function openMealPlanModal(dateStr) {
  document.getElementById("mp-date").value = dateStr;

  const catSel = document.getElementById("mp-category");
  if (mealCategories.length > 0) {
    catSel.innerHTML = mealCategories.map(c =>
      `<option value="${escapeHtml(c.mealCategoryId)}">${escapeHtml(c.categoryName)}</option>`
    ).join("");
  } else {
    catSel.innerHTML = `<option value="">Dinner</option>`;
  }

  const recSel = document.getElementById("mp-recipe-pick");
  recSel.innerHTML = `<option value="">-- Custom / Type below --</option>` +
    savedRecipes.map(r =>
      `<option value="${escapeHtml(r.mealRecipeId)}">${escapeHtml((r.recipeName || "").trim())}</option>`
    ).join("");

  document.getElementById("mp-name").value = "";
  document.getElementById("mp-remark").value = "";
  document.getElementById("meal-plan-modal").classList.add("open");
}

function closeMealPlanModal() {
  document.getElementById("meal-plan-modal").classList.remove("open");
}

function onRecipePickChange() {
  const recId = document.getElementById("mp-recipe-pick").value;
  if (!recId) return;
  const found = savedRecipes.find(r => String(r.mealRecipeId) === String(recId));
  if (found) {
    document.getElementById("mp-name").value = (found.recipeName || "").trim();
  }
}

async function saveMealPlan() {
  const dateStr = document.getElementById("mp-date").value;
  const mealCategoryId = document.getElementById("mp-category").value || null;
  const mealRecipeId = document.getElementById("mp-recipe-pick").value || null;
  const recipeName = document.getElementById("mp-name").value.trim();
  const mealRemark = document.getElementById("mp-remark").value.trim();
  if (!dateStr || !recipeName) return;

  const errBox = document.getElementById("meals-error");
  errBox.style.display = "none";

  try {
    const res = await fetch("/api/meals/plans", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        date: dateStr,
        recipeName,
        mealCategoryId,
        mealRecipeId,
        mealRemark
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save meal plan");
    closeMealPlanModal();
    loadMealsTab();
  } catch (err) {
    errBox.textContent = `Could not save meal: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function deleteMealPlan(mealPlanId, name) {
  if (!confirm(`Remove "${name}" from the meal plan?`)) return;
  const errBox = document.getElementById("meals-error");
  errBox.style.display = "none";
  try {
    const res = await fetch(`/api/meals/plans/${encodeURIComponent(mealPlanId)}`, {
      method: "DELETE"
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to remove meal plan");
    loadMealsTab();
  } catch (err) {
    errBox.textContent = `Could not remove meal: ${err.message}`;
    errBox.style.display = "block";
  }
}

function formatIngredientLine(ing) {
  if (typeof ing === "string") return ing;
  if (!ing || typeof ing !== "object") return "";
  const qty = (ing.dosage || ing.quantity || ing.amount || "").toString().trim();
  const unit = (ing.unit || "").toString().trim();
  const name = (ing.name || ing.ingredientName || ing.content || "").toString().trim();
  return [qty, unit, name].filter(Boolean).join(" ").trim();
}

function formatStepLine(st) {
  if (typeof st === "string") return st;
  if (!st || typeof st !== "object") return "";
  return (st.content || st.stepDesc || st.description || st.text || "").toString().trim();
}

async function openRecipeModal(mealRecipeId = null) {
  const errBox = document.getElementById("recipe-modal-error");
  errBox.style.display = "none";

  document.getElementById("rec-id").value = mealRecipeId || "";
  document.getElementById("rec-version").value = "";
  document.getElementById("rec-name").value = "";
  document.getElementById("rec-servings").value = "4";
  document.getElementById("rec-desc").value = "";
  document.getElementById("rec-ingredients").value = "";
  document.getElementById("rec-steps").value = "";

  const delBtn = document.getElementById("rec-delete-btn");
  document.getElementById("recipe-modal-title").textContent = mealRecipeId ? "Edit Recipe" : "New Recipe";
  delBtn.style.display = mealRecipeId ? "inline-block" : "none";
  document.getElementById("recipe-modal").classList.add("open");

  if (!mealRecipeId) return;

  try {
    const res = await fetch(`/api/recipes/${encodeURIComponent(mealRecipeId)}`, { cache: "no-store" });
    const detail = await res.json();
    if (!res.ok) throw new Error(detail.detail || "Failed to load recipe details");

    document.getElementById("rec-version").value = detail.version ?? "";
    document.getElementById("rec-name").value = (detail.recipeName || "").trim();
    document.getElementById("rec-servings").value = detail.servings || 1;
    document.getElementById("rec-desc").value = (detail.recipeDesc || "").trim();

    const ingLines = (detail.ingredients || []).map(formatIngredientLine).filter(Boolean);
    const stepLines = (detail.steps || []).map(formatStepLine).filter(Boolean);
    document.getElementById("rec-ingredients").value = ingLines.join("\n");
    document.getElementById("rec-steps").value = stepLines.join("\n");
  } catch (err) {
    errBox.textContent = `Could not load recipe: ${err.message}`;
    errBox.style.display = "block";
  }
}

function closeRecipeModal() {
  document.getElementById("recipe-modal").classList.remove("open");
}

async function saveRecipe() {
  const errBox = document.getElementById("recipe-modal-error");
  errBox.style.display = "none";

  const mealRecipeId = document.getElementById("rec-id").value || null;
  const versionRaw = document.getElementById("rec-version").value;
  const version = versionRaw !== "" ? Number(versionRaw) : null;
  const recipeName = document.getElementById("rec-name").value.trim();
  const servings = Number(document.getElementById("rec-servings").value) || 1;
  const recipeDesc = document.getElementById("rec-desc").value.trim();

  if (!recipeName) {
    errBox.textContent = "Recipe name is required.";
    errBox.style.display = "block";
    return;
  }

  const ingredients = document.getElementById("rec-ingredients").value
    .split("\n")
    .map(l => l.trim())
    .filter(Boolean)
    .map((line, idx) => ({ ingredientName: line, dosage: "", sortOrder: idx }));

  const steps = document.getElementById("rec-steps").value
    .split("\n")
    .map(l => l.trim())
    .filter(Boolean)
    .map((line, idx) => ({ description: line, sortOrder: idx }));

  try {
    const res = await fetch("/api/recipes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        recipeName,
        recipeDesc,
        servings,
        ingredients,
        steps,
        mealRecipeId,
        version
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save recipe");
    closeRecipeModal();
    loadMealsTab();
  } catch (err) {
    errBox.textContent = `Could not save recipe: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function deleteRecipe() {
  const mealRecipeId = document.getElementById("rec-id").value;
  const name = document.getElementById("rec-name").value.trim() || "this recipe";
  if (!mealRecipeId || !confirm(`Permanently delete "${name}"?`)) return;

  const errBox = document.getElementById("recipe-modal-error");
  errBox.style.display = "none";
  try {
    const res = await fetch(`/api/recipes/${encodeURIComponent(mealRecipeId)}`, {
      method: "DELETE"
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete recipe");
    closeRecipeModal();
    loadMealsTab();
  } catch (err) {
    errBox.textContent = `Could not delete recipe: ${err.message}`;
    errBox.style.display = "block";
  }
}
