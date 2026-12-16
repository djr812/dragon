let rewardsData = [];
let selectedRewardMember = "All";
let showRedeemedRewards = false;

async function loadRewardsTab() {
  const errBox = document.getElementById("rewards-error");
  errBox.style.display = "none";
  document.getElementById("rewards-members-grid").innerHTML = `<p class="muted">Loading star balances...</p>`;
  document.getElementById("rewards-list").innerHTML = `<p class="muted">Loading rewards...</p>`;

  try {
    const res = await fetch("/api/rewards", { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load rewards");
    rewardsData = Array.isArray(data) ? data : [];
    populateRewardMemberSelect();
    renderRewardsMembers();
    renderRewardsList();
  } catch (err) {
    errBox.textContent = `Could not load rewards: ${err.message}`;
    errBox.style.display = "block";
    document.getElementById("rewards-members-grid").innerHTML = "";
    document.getElementById("rewards-list").innerHTML = "";
  }
}

function populateRewardMemberSelect() {
  const sel = document.getElementById("rw-member");
  if (!sel) return;
  const current = sel.value;
  sel.innerHTML = rewardsData
    .map(m => `<option value="${escapeHtml(m.userCalendarCategoryId)}">${escapeHtml(m.categoryName)}</option>`)
    .join("");
  if (current) sel.value = current;
}

function setRewardMemberFilter(memberId) {
  selectedRewardMember = memberId;
  renderRewardsList();
}

function toggleShowRedeemed() {
  showRedeemedRewards = !showRedeemedRewards;
  renderRewardsList();
}

function renderRewardsMembers() {
  const grid = document.getElementById("rewards-members-grid");
  if (rewardsData.length === 0) {
    grid.innerHTML = `<p class="muted">No family members found.</p>`;
    return;
  }

  grid.innerHTML = rewardsData.map(m => {
    const id = escapeHtml(m.userCalendarCategoryId);
    const name = escapeHtml(m.categoryName || "Unknown");
    const color = escapeHtml(m.categoryColor || "#60a5fa");
    const stars = Number(m.starCount || 0);
    const rewardCount = Array.isArray(m.rewardList) ? m.rewardList.length : 0;

    return `
      <div style="flex:1;min-width:170px;background:#0f172a;border:1px solid #334155;border-left:4px solid ${color};border-radius:10px;padding:0.75rem">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.4rem">
          <strong>${name}</strong>
          <span class="badge star" style="font-size:0.95rem">★ ${stars}</span>
        </div>
        <div class="muted" style="font-size:0.8rem;margin-bottom:0.6rem">${rewardCount} reward${rewardCount === 1 ? "" : "s"}</div>
        <div class="row" style="gap:0.4rem;margin-bottom:0">
          <button type="button" class="secondary small" style="flex:1" onclick="openStarsModal('${id}')">± Stars</button>
          <button type="button" class="secondary small" style="flex:1" onclick="openHistoryModal('${id}')">History</button>
        </div>
      </div>
    `;
  }).join("");
}

function renderRewardsList() {
  const chipsEl = document.getElementById("rewards-member-chips");
  const allChips = [
    { id: "All", name: "All" },
    ...rewardsData.map(m => ({ id: m.userCalendarCategoryId, name: m.categoryName }))
  ];
  chipsEl.innerHTML = allChips.map(c => `
    <button type="button" class="chip ${selectedRewardMember === c.id ? "active" : ""}" onclick="setRewardMemberFilter('${escapeHtml(c.id)}')">
      ${escapeHtml(c.name)}
    </button>
  `).join("");

  const flat = [];
  for (const m of rewardsData) {
    if (selectedRewardMember !== "All" && m.userCalendarCategoryId !== selectedRewardMember) continue;
    const memberStars = Number(m.starCount || 0);
    for (const r of (m.rewardList || [])) {
      flat.push({
        ...r,
        memberId: m.userCalendarCategoryId,
        memberName: m.categoryName,
        memberColor: m.categoryColor || "#60a5fa",
        memberStars
      });
    }
  }

  const redeemedCount = flat.filter(r => Number(r.isExchanged || 0) === 1).length;
  const visible = showRedeemedRewards
    ? flat
    : flat.filter(r => Number(r.isExchanged || 0) !== 1);

  const toggleBtn = document.getElementById("rewards-redeemed-btn");
  if (toggleBtn) {
    toggleBtn.textContent = showRedeemedRewards
      ? `Hide Redeemed (${redeemedCount})`
      : `Show Redeemed (${redeemedCount})`;
    toggleBtn.style.display = redeemedCount > 0 ? "inline-block" : "none";
  }

  document.getElementById("rewards-count").textContent = String(visible.length);
  const listEl = document.getElementById("rewards-list");

  if (visible.length === 0) {
    listEl.innerHTML = `<p class="muted">${
      redeemedCount > 0
        ? 'All rewards here are redeemed. Tap "Show Redeemed" to view them.'
        : 'No rewards yet. Tap "+ Add Reward" to create one.'
    }</p>`;
    return;
  }

  // Sort active rewards above redeemed rewards
  visible.sort((a, b) => Number(a.isExchanged || 0) - Number(b.isExchanged || 0));

  listEl.innerHTML = `<ul>` + visible.map(r => {
    const isRedeemed = Number(r.isExchanged || 0) === 1;
    const cost = Math.max(1, Number(r.exchangeQuantity || 1));
    const pct = Math.min(100, Math.round((r.memberStars / cost) * 100));
    const canRedeem = !isRedeemed && r.memberStars >= cost;
    const emoji = r.emoji ? `${escapeHtml(r.emoji)} ` : "";

    const statusBadge = isRedeemed
      ? `<span class="badge" style="background:#334155;color:#94a3b8">✓ Redeemed${r.exchangedTime ? " · " + escapeHtml(r.exchangedTime.slice(0, 10)) : ""}</span>`
      : (canRedeem
          ? `<span class="badge" style="background:#065f46;color:#d1fae5">Ready!</span>`
          : `<span class="badge">${pct}%</span>`);

    const progressBar = isRedeemed ? "" : `
        <div style="background:#1e293b;border-radius:999px;height:6px;overflow:hidden">
          <div style="width:${pct}%;height:100%;background:${canRedeem ? "#10b981" : escapeHtml(r.memberColor)};transition:width 0.25s"></div>
        </div>`;

    return `
      <li class="item ${isRedeemed ? "checked" : ""}" style="flex-direction:column;align-items:stretch;gap:0.45rem">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem">
          <div class="item-main" onclick="openRewardModal('${escapeHtml(r.id)}', '${escapeHtml(r.memberId)}')">
            <span class="item-text">
              ${emoji}${escapeHtml(r.title)}
              <span class="badge star">★ ${cost}</span>
              <span class="badge" style="border-left:3px solid ${escapeHtml(r.memberColor)}">${escapeHtml(r.memberName)}</span>
              ${statusBadge}
            </span>
          </div>
          <div class="item-actions">
            ${canRedeem ? `<button type="button" class="pantry-btn set" title="Redeem this reward" onclick="redeemReward('${escapeHtml(r.id)}')">★ Redeem</button>` : ""}
            <button type="button" class="icon-btn" title="Edit reward" onclick="openRewardModal('${escapeHtml(r.id)}', '${escapeHtml(r.memberId)}')">✎</button>
          </div>
        </div>
        ${progressBar}
      </li>
    `;
  }).join("") + `</ul>`;
}

function openRewardModal(rewardId = null, memberId = null) {
  const errBox = document.getElementById("reward-modal-error");
  errBox.style.display = "none";
  const delBtn = document.getElementById("rw-delete-btn");
  populateRewardMemberSelect();

  if (rewardId) {
    let found = null;
    for (const m of rewardsData) {
      const match = (m.rewardList || []).find(r => String(r.id) === String(rewardId));
      if (match) {
        found = { ...match, memberId: m.userCalendarCategoryId };
        break;
      }
    }
    if (!found) return;
    document.getElementById("reward-modal-title").textContent = "Edit Reward";
    document.getElementById("rw-id").value = found.id;
    document.getElementById("rw-title").value = found.title || "";
    document.getElementById("rw-stars").value = found.exchangeQuantity || 50;
    document.getElementById("rw-member").value = memberId || found.memberId;
    document.getElementById("rw-desc").value = found.description || "";
    document.getElementById("rw-repeatable").checked = Number(found.isRepeatable ?? 1) === 1;
    if (delBtn) delBtn.style.display = "inline-block";
  } else {
    document.getElementById("reward-modal-title").textContent = "Add Reward";
    document.getElementById("rw-id").value = "";
    document.getElementById("rw-title").value = "";
    document.getElementById("rw-stars").value = "50";
    if (selectedRewardMember !== "All") {
      document.getElementById("rw-member").value = selectedRewardMember;
    }
    document.getElementById("rw-desc").value = "";
    document.getElementById("rw-repeatable").checked = true;
    if (delBtn) delBtn.style.display = "none";
  }

  document.getElementById("reward-modal").classList.add("open");
}

function closeRewardModal() {
  document.getElementById("reward-modal").classList.remove("open");
}

async function saveReward() {
  const errBox = document.getElementById("reward-modal-error");
  errBox.style.display = "none";

  const id = document.getElementById("rw-id").value.trim();
  const title = document.getElementById("rw-title").value.trim();
  const exchangeQuantity = Math.max(1, Number(document.getElementById("rw-stars").value) || 1);
  const memberId = document.getElementById("rw-member").value;
  const description = document.getElementById("rw-desc").value.trim();
  const isRepeatable = document.getElementById("rw-repeatable").checked ? 1 : 0;

  if (!title || !memberId) {
    errBox.textContent = "Reward title and family member are required.";
    errBox.style.display = "block";
    return;
  }

  const url = id ? `/api/rewards/${encodeURIComponent(id)}` : "/api/rewards";
  const method = id ? "PUT" : "POST";

  try {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        exchangeQuantity,
        memberIds: [memberId],
        description,
        isRepeatable
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to save reward");
    closeRewardModal();
    showToast(id ? `Updated "${title}"` : `Added "${title}"`, false);
    loadRewardsTab();
  } catch (err) {
    errBox.textContent = `Could not save reward: ${err.message}`;
    errBox.style.display = "block";
  }
}

function openStarsModal(memberId) {
  const member = rewardsData.find(m => m.userCalendarCategoryId === memberId);
  if (!member) return;
  document.getElementById("stars-modal-error").style.display = "none";
  document.getElementById("stars-modal-title").textContent = `Adjust Stars — ${member.categoryName} (★ ${member.starCount || 0})`;
  document.getElementById("st-member-id").value = memberId;
  document.getElementById("st-amount").value = "5";
  document.getElementById("st-remark").value = "";
  document.getElementById("stars-modal").classList.add("open");
}

function closeStarsModal() {
  document.getElementById("stars-modal").classList.remove("open");
}

function setStarQuick(val) {
  document.getElementById("st-amount").value = String(val);
}

async function submitGiveStars() {
  const errBox = document.getElementById("stars-modal-error");
  errBox.style.display = "none";

  const memberId = document.getElementById("st-member-id").value;
  const starCount = parseInt(document.getElementById("st-amount").value, 10);
  const remark = document.getElementById("st-remark").value.trim();

  if (!starCount || isNaN(starCount)) {
    errBox.textContent = "Enter a non-zero number of stars (e.g. 5 or -5).";
    errBox.style.display = "block";
    return;
  }

  try {
    const res = await fetch("/api/rewards/give", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ memberIds: [memberId], starCount, remark })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to update stars");
    closeStarsModal();
    const sign = starCount > 0 ? `+${starCount}` : `${starCount}`;
    showToast(`Applied ${sign} ★`, false);
    loadRewardsTab();
  } catch (err) {
    errBox.textContent = `Could not update stars: ${err.message}`;
    errBox.style.display = "block";
  }
}

async function openHistoryModal(memberId) {
  const member = rewardsData.find(m => m.userCalendarCategoryId === memberId);
  const name = member ? member.categoryName : "Member";
  document.getElementById("history-modal-title").textContent = `Star History — ${name}`;
  const bodyEl = document.getElementById("history-modal-body");
  bodyEl.innerHTML = `<p class="muted">Loading history...</p>`;
  document.getElementById("history-modal").classList.add("open");

  try {
    const res = await fetch(`/api/rewards/history/${encodeURIComponent(memberId)}?page_size=25&page_num=1`, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to load history");
    const rows = Array.isArray(data.rows) ? data.rows : [];
    if (rows.length === 0) {
      bodyEl.innerHTML = `<p class="muted">No star history recorded yet.</p>`;
      return;
    }

    bodyEl.innerHTML = `<ul>` + rows.map(row => {
      const before = Number(row.beforeStar ?? 0);
      const after = Number(row.afterStar ?? 0);
      const isDeduct = after < before || Number(row.operationType) === 1;
      const change = Number(row.starChange ?? Math.abs(after - before));
      const deltaText = isDeduct ? `-${change}` : `+${change}`;
      const deltaColor = isDeduct ? "#f87171" : "#34d399";
      const label = row.bizTitle || row.remark || (isDeduct ? "Stars deducted" : "Stars awarded");
      const timeStr = row.createTime || "";

      return `
        <li class="item">
          <div class="item-main">
            <span class="item-text">${escapeHtml(label)}</span>
            <div class="muted" style="font-size:0.78rem">${escapeHtml(timeStr)} · ${before} → ${after} ★</div>
          </div>
          <strong style="color:${deltaColor};white-space:nowrap">${deltaText} ★</strong>
        </li>
      `;
    }).join("") + `</ul>`;
  } catch (err) {
    bodyEl.innerHTML = `<div class="error-banner">Could not load history: ${escapeHtml(err.message)}</div>`;
  }
}

function closeHistoryModal() {
  document.getElementById("history-modal").classList.remove("open");
}


async function deleteReward() {
  const id = document.getElementById("rw-id").value.trim();
  const title = document.getElementById("rw-title").value.trim() || "this reward";
  if (!id || !confirm(`Permanently delete "${title}" from Dragon Touch?`)) return;

  const errBox = document.getElementById("reward-modal-error");
  errBox.style.display = "none";
  try {
    const res = await fetch(`/api/rewards/${encodeURIComponent(id)}`, { method: "DELETE" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to delete reward");
    closeRewardModal();
    showToast(`Deleted "${title}"`, false);
    loadRewardsTab();
  } catch (err) {
    errBox.textContent = `Could not delete reward: ${err.message}`;
    errBox.style.display = "block";
  }
}


async function redeemReward(rewardId) {
  let found = null;
  for (const m of rewardsData) {
    const match = (m.rewardList || []).find(r => String(r.id) === String(rewardId));
    if (match) {
      found = { ...match, memberName: m.categoryName };
      break;
    }
  }
  const title = found ? found.title : "this reward";
  const cost = found ? Number(found.exchangeQuantity || 0) : 0;
  const who = found ? found.memberName : "this member";

  if (!confirm(`Redeem "${title}" for ${who} (-${cost} ★)?`)) return;

  const errBox = document.getElementById("rewards-error");
  errBox.style.display = "none";
  try {
    const res = await fetch(`/api/rewards/${encodeURIComponent(rewardId)}/redeem`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to redeem reward");
    showToast(`Redeemed "${title}" (-${cost} ★)`, false);
    loadRewardsTab();
  } catch (err) {
    errBox.textContent = `Could not redeem reward: ${err.message}`;
    errBox.style.display = "block";
  }
}
