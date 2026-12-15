let toastTimer = null;

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatTime(ts) {
  if (!ts) return "";
  const d = new Date(ts.replace(" ", "T"));
  if (isNaN(d.getTime())) return ts;
  return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function getLocalDateStr(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function formatDayHeading(dateStr) {
  const [y, m, d] = dateStr.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return dt.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });
}

function showToast(text, showUndoBtn = false) {
  document.getElementById("undo-toast-text").textContent = text;
  document.getElementById("undo-toast-btn").style.display = showUndoBtn ? "inline-block" : "none";
  const toast = document.getElementById("undo-toast");
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 4000);
}

function showTab(tab) {
  document.getElementById("view-groceries").style.display = tab === "groceries" ? "block" : "none";
  document.getElementById("view-chores").style.display = tab === "chores" ? "block" : "none";
  document.getElementById("view-meals").style.display = tab === "meals" ? "block" : "none";
  document.getElementById("tab-groceries").classList.toggle("active", tab === "groceries");
  document.getElementById("tab-chores").classList.toggle("active", tab === "chores");
  document.getElementById("tab-meals").classList.toggle("active", tab === "meals");

  if (tab === "groceries") loadGroceries();
  if (tab === "chores") {
    loadECalendarChores();
    loadLocalChoreReports();
  }
  if (tab === "meals") {
    loadMealsTab();
  }
}

async function logout() {
  await fetch("/api/logout", { method: "POST" });
  window.location.href = "/login";
}
