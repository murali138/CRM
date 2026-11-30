/* GigBridge Frontend Application */
const TOKEN_KEY = "gigbridge_session_token";

const state = {
  token: sessionStorage.getItem(TOKEN_KEY) || "",
  user: null,
  currentView: "entry",
  gigs: [],
  gigFilter: "all",
  conversations: [],
  activeConvId: null,
  messages: [],
  lastMessageId: 0,
  chatScope: "mine",
  pendingGigFile: null,
  pendingChatFile: null,
  pollTimer: null,
};

// ------------------------------------------------------------------
// Helpers
// ------------------------------------------------------------------
function $(id) {
  return document.getElementById(id);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatCurrency(val) {
  const num = Number(val || 0);
  return `₹${num.toLocaleString("en-IN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
}

function formatTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function initials(name) {
  return (name || "U")
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");
}

function statusLabel(status) {
  const map = {
    open: "Open Gig",
    in_progress: "In Progress",
    completed: "Completed • Pending Review",
    approved: "Approved & Paid",
  };
  return map[status] || status;
}

function roleLabel(role) {
  if (role === "client") return "Hire Freelancer";
  if (role === "freelancer") return "Work Freelancer";
  if (role === "admin") return "Admin";
  return role;
}

function toast(message, kind = "info") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  $("toastContainer").appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  if (options.body && typeof options.body !== "string") {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Could not read file."));
    reader.readAsDataURL(file);
  });
}

async function uploadSelectedFile(file) {
  const dataUrl = await readFileAsBase64(file);
  return api("/api/upload", {
    method: "POST",
    body: {
      filename: file.name,
      content_base64: dataUrl,
    },
  });
}

// ------------------------------------------------------------------
// Navigation & View Switching
// ------------------------------------------------------------------
function setView(viewName) {
  state.currentView = viewName;
  const views = ["entry", "workspace", "upload", "chat", "directory"];
  for (const v of views) {
    $(`${v}View`).classList.toggle("hidden", v !== viewName);
  }
  document.querySelectorAll(".nav-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });

  if (viewName === "chat") {
    startChatPolling();
    loadConversations();
  } else {
    stopChatPolling();
  }

  if (viewName === "workspace") {
    loadWorkspaceData();
  } else if (viewName === "directory") {
    loadDirectory();
  } else if (viewName === "entry") {
    loadEntryStats();
  }
}

function openModal(id) {
  $(id).classList.remove("hidden");
}

function closeModal(id) {
  $(id).classList.add("hidden");
}

// ------------------------------------------------------------------
// Auth & Entry Portals
// ------------------------------------------------------------------
function openAuthModal(role, mode = "login") {
  $("authRoleInput").value = role;
  $("authRoleLabel").textContent = roleLabel(role);
  $("authRoleLabel").className = `role-chip role-${role}`;
  const modeTabs = document.querySelector(".auth-mode-tabs");
  if (modeTabs) {
    modeTabs.classList.toggle("hidden", role === "admin");
  }
  setAuthTab(role === "admin" ? "login" : mode);
  openModal("authModal");
}

function setAuthTab(mode) {
  document.querySelectorAll(".auth-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.authTab === mode);
  });
  const isReg = mode === "register";
  $("registerOnlyFields").classList.toggle("hidden", !isReg);
  $("authModalTitle").textContent = isReg ? "Create Your Account" : "Sign In to Portal";
  $("authSubmitBtn").textContent = isReg ? "Create Account & Enter" : "Sign In";
  $("authForm").dataset.mode = mode;
}

async function completeLogin(result) {
  state.token = result.token;
  state.user = result.user;
  sessionStorage.setItem(TOKEN_KEY, state.token);
  closeModal("authModal");
  renderTopbar();
  configureRoleDefaults();
  setView("workspace");
  loadConversations();
  toast(`Signed in as ${state.user.name} (${roleLabel(state.user.role)})`, "success");
}

async function loginDemo(role) {
  try {
    const res = await api("/api/auth/demo", {
      method: "POST",
      body: { role },
    });
    await completeLogin(res);
  } catch (err) {
    toast(err.message, "error");
  }
}

async function logout() {
  try {
    if (state.token) {
      await api("/api/auth/logout", { method: "POST" });
    }
  } catch {
    // ignore logout errors
  }
  state.token = "";
  state.user = null;
  state.activeConvId = null;
  sessionStorage.removeItem(TOKEN_KEY);
  stopChatPolling();
  renderTopbar();
  setView("entry");
  toast("Signed out");
}

function configureRoleDefaults() {
  const role = state.user?.role;
  $("navUploadBtn").classList.toggle("hidden", !(role === "client" || role === "admin"));
  $("adminChatScope").classList.toggle("hidden", role !== "admin");
  if (role === "client") {
    state.gigFilter = "mine";
  } else if (role === "freelancer") {
    state.gigFilter = "open";
  } else {
    state.gigFilter = "all";
  }
}

function renderTopbar() {
  const nav = $("mainNav");
  const actions = $("topbarActions");
  if (!state.user) {
    nav.classList.add("hidden");
    actions.innerHTML = `
      <button class="btn btn-outline-hire btn-sm" type="button" onclick="openAuthModal('client')">Hire Login</button>
      <button class="btn btn-outline-work btn-sm" type="button" onclick="openAuthModal('freelancer')">Freelancer Login</button>
    `;
    return;
  }

  nav.classList.remove("hidden");
  actions.innerHTML = `
    <span class="role-chip role-${escapeHtml(state.user.role)}">${escapeHtml(roleLabel(state.user.role))}</span>
    <span class="small"><strong>${escapeHtml(state.user.name)}</strong></span>
    <button class="btn btn-ghost btn-sm" type="button" id="switchPortalBtn">Switch Portal</button>
    <button class="btn btn-ghost btn-sm" type="button" id="logoutBtn">Sign Out</button>
  `;
  $("switchPortalBtn").onclick = () => setView("entry");
  $("logoutBtn").onclick = logout;
}

async function loadEntryStats() {
  try {
    const data = await api("/api/stats");
    const s = data.stats || {};
    $("statOpen").textContent = s.open_gigs ?? 0;
    $("statActive").textContent = s.in_progress_gigs ?? 0;
    $("statCompleted").textContent = (Number(s.completed_gigs || 0) + Number(s.approved_gigs || 0));
    $("statFreelancers").textContent = s.freelancers ?? 0;
  } catch {
    // ignore on startup
  }
}

// ------------------------------------------------------------------
// Workspace & Gigs
// ------------------------------------------------------------------
async function loadWorkspaceData() {
  if (!state.user) return;
  renderWorkspaceHeader();
  try {
    const [gigsRes, statsRes] = await Promise.all([api("/api/gigs"), api("/api/stats")]);
    state.gigs = gigsRes.gigs || [];
    renderKpis(statsRes.stats || {});
    renderFilterTabs();
    renderGigsGrid();
  } catch (err) {
    toast(err.message, "error");
  }
}

function renderWorkspaceHeader() {
  const u = state.user;
  const chip = $("bannerRoleChip");
  chip.className = `role-chip role-${u.role}`;
  chip.textContent = roleLabel(u.role);

  const actions = $("bannerActions");
  if (u.role === "client") {
    $("bannerTitle").textContent = `Hire Freelancer Dashboard — ${u.name}`;
    $("bannerSubtitle").textContent = "Upload gigs with work details, track accepted tasks, review deliverables, and chat with freelancers.";
    actions.innerHTML = `
      <button class="btn btn-hire" type="button" onclick="setView('upload')">+ Upload New Gig</button>
      <button class="btn btn-ghost" type="button" onclick="setView('chat')">Open Chat Page</button>
    `;
  } else if (u.role === "freelancer") {
    $("bannerTitle").textContent = `Work Freelancer Dashboard — ${u.name}`;
    $("bannerSubtitle").textContent = "Browse open gigs uploaded by Clients & Admin, click Accept Gig to start, and mark tasks complete when done.";
    actions.innerHTML = `
      <button class="btn btn-work" type="button" onclick="setFilterAndRender('open')">Browse Open Gigs</button>
      <button class="btn btn-ghost" type="button" onclick="setFilterAndRender('assigned')">My Accepted Tasks</button>
      <button class="btn btn-ghost" type="button" onclick="setView('chat')">Open Chat Page</button>
    `;
  } else {
    $("bannerTitle").textContent = `Admin Operations Console — ${u.name}`;
    $("bannerSubtitle").textContent = "Upload platform gigs, oversee all client & freelancer workflows, approve tasks, and moderate conversations.";
    actions.innerHTML = `
      <button class="btn btn-dark" type="button" onclick="setView('upload')">+ Upload Admin Gig</button>
      <button class="btn btn-ghost" type="button" onclick="setView('chat')">All Platform Chats</button>
    `;
  }
}

function renderKpis(stats) {
  const myPosted = state.gigs.filter((g) => g.posted_by_id === state.user.id);
  const myAssigned = state.gigs.filter((g) => g.assigned_to_id === state.user.id);

  let cards = [];
  if (state.user.role === "client") {
    cards = [
      ["My Uploaded Gigs", myPosted.length],
      ["Open for Talent", myPosted.filter((g) => g.status === "open").length],
      ["In Progress", myPosted.filter((g) => g.status === "in_progress").length],
      ["Completed / Approved", myPosted.filter((g) => g.status === "completed" || g.status === "approved").length],
    ];
  } else if (state.user.role === "freelancer") {
    cards = [
      ["Open Marketplace Gigs", stats.open_gigs ?? 0],
      ["My Active Tasks", myAssigned.filter((g) => g.status === "in_progress").length],
      ["My Completed Tasks", myAssigned.filter((g) => g.status === "completed" || g.status === "approved").length],
      ["Earned / Approved", formatCurrency(myAssigned.filter((g) => g.status === "approved").reduce((a, b) => a + Number(b.budget || 0), 0))],
    ];
  } else {
    cards = [
      ["Total Platform Gigs", stats.total_gigs ?? 0],
      ["Open Gigs", stats.open_gigs ?? 0],
      ["In Progress", stats.in_progress_gigs ?? 0],
      ["Total Gig Value", formatCurrency(stats.total_budget ?? 0)],
    ];
  }

  $("kpiRow").innerHTML = cards
    .map(([label, val]) => `<div class="kpi-card"><span>${escapeHtml(label)}</span><strong>${escapeHtml(val)}</strong></div>`)
    .join("");
}

function renderFilterTabs() {
  const role = state.user.role;
  const tabs =
    role === "client"
      ? [
          ["mine", "My Uploaded Gigs"],
          ["all", "All Marketplace Gigs"],
          ["in_progress", "In Progress"],
          ["completed", "Needs Review"],
          ["approved", "Approved"],
        ]
      : role === "freelancer"
      ? [
          ["open", "Open Gigs to Accept"],
          ["assigned", "My Accepted Tasks"],
          ["completed_mine", "My Completed Work"],
          ["all", "All Gigs"],
        ]
      : [
          ["all", "All Gigs"],
          ["open", "Open"],
          ["in_progress", "In Progress"],
          ["completed", "Pending Review"],
          ["approved", "Approved"],
          ["mine", "Uploaded by Admin"],
        ];

  $("gigFilterTabs").innerHTML = tabs
    .map(
      ([id, label]) =>
        `<button class="filter-tab ${state.gigFilter === id ? "active" : ""}" type="button" onclick="setFilterAndRender('${id}')">${escapeHtml(label)}</button>`
    )
    .join("");
}

function setFilterAndRender(filterId) {
  state.gigFilter = filterId;
  renderFilterTabs();
  renderGigsGrid();
}

function getFilteredGigs() {
  const q = ($("gigSearchInput").value || "").trim().toLowerCase();
  const cat = $("gigCategoryFilter").value;
  return state.gigs.filter((g) => {
    if (cat !== "all" && g.category !== cat) return false;
    if (q) {
      const blob = `${g.title} ${g.description} ${g.work_details} ${g.skills_required}`.toLowerCase();
      if (!blob.includes(q)) return false;
    }
    const f = state.gigFilter;
    if (f === "mine") return g.posted_by_id === state.user.id;
    if (f === "assigned") return g.assigned_to_id === state.user.id && g.status === "in_progress";
    if (f === "completed_mine") return g.assigned_to_id === state.user.id && (g.status === "completed" || g.status === "approved");
    if (f !== "all") return g.status === f;
    return true;
  });
}

function renderGigsGrid() {
  const list = getFilteredGigs();
  const grid = $("gigsGrid");
  if (!list.length) {
    grid.innerHTML = `<div class="empty-box"><strong>No gigs match this filter yet.</strong><p class="muted">Try switching tabs or upload a new gig.</p></div>`;
    return;
  }

  grid.innerHTML = list
    .map((g) => {
      const skills = (g.skills_required || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 4);
      const canAccept = state.user.role === "freelancer" && g.status === "open";
      const canComplete = state.user.role === "freelancer" && g.status === "in_progress" && g.assigned_to_id === state.user.id;
      const canReview = (state.user.role === "admin" || g.posted_by_id === state.user.id) && g.status === "completed";

      return `
        <article class="gig-card">
          <div class="gig-card-top">
            <span class="status-pill status-${escapeHtml(g.status)}">${escapeHtml(statusLabel(g.status))}</span>
            <span class="gig-budget">${formatCurrency(g.budget)}</span>
          </div>
          <div>
            <div class="small muted">${escapeHtml(g.category)} • Posted by ${escapeHtml(g.poster_name)} (${escapeHtml(g.posted_by_role)})</div>
            <h3>${escapeHtml(g.title)}</h3>
          </div>
          <p class="gig-desc">${escapeHtml(g.description)}</p>
          ${skills.length ? `<div class="skill-tags">${skills.map((s) => `<span class="skill-tag">${escapeHtml(s)}</span>`).join("")}</div>` : ""}
          <div class="gig-meta-row">
            <span>${g.deadline ? `Due ${escapeHtml(g.deadline)}` : "Flexible deadline"}</span>
            <span>${g.assignee_name ? `Assigned: ${escapeHtml(g.assignee_name)}` : "Unassigned"}</span>
          </div>
          <div class="gig-card-actions">
            <button class="btn btn-ghost btn-sm" type="button" onclick="openGigModal(${g.id})">View Work Details</button>
            ${canAccept ? `<button class="btn btn-work btn-sm" type="button" onclick="acceptGigAction(${g.id})">Accept Gig</button>` : ""}
            ${canComplete ? `<button class="btn btn-primary btn-sm" type="button" onclick="openGigModal(${g.id})">Complete Task</button>` : ""}
            ${canReview ? `<button class="btn btn-hire btn-sm" type="button" onclick="openGigModal(${g.id})">Review Submission</button>` : ""}
          </div>
        </article>
      `;
    })
    .join("");
}

async function openGigModal(gigId) {
  try {
    const res = await api(`/api/gigs/${gigId}`);
    const g = res.gig;
    const isFreelancer = state.user.role === "freelancer";
    const isOwnerOrAdmin = state.user.role === "admin" || g.posted_by_id === state.user.id;
    const isAssigned = g.assigned_to_id === state.user.id;

    let actionHtml = "";
    if (isFreelancer && g.status === "open") {
      actionHtml = `
        <div class="detail-section">
          <h4>Ready to take this gig?</h4>
          <p class="muted small">Clicking Accept claims this gig immediately and opens a live chat with ${escapeHtml(g.poster_name)}.</p>
          <button class="btn btn-work" type="button" onclick="acceptGigAction(${g.id}, true)">Accept Gig &amp; Start Task</button>
        </div>
      `;
    } else if (isFreelancer && isAssigned && g.status === "in_progress") {
      actionHtml = `
        <form id="completeTaskForm" class="detail-section">
          <h4>Submit &amp; Complete Task</h4>
          ${g.revision_note ? `<p class="small" style="color:var(--amber)"><strong>Revision requested:</strong> ${escapeHtml(g.revision_note)}</p>` : ""}
          <div class="gig-form">
            <label class="field">
              <span>Completion Summary *</span>
              <textarea id="submitNotesInput" rows="3" required placeholder="Describe what you built/delivered..."></textarea>
            </label>
            <label class="field">
              <span>Deliverable Link / Repository URL (Optional)</span>
              <input type="text" id="submitUrlInput" placeholder="https://..." />
            </label>
            <label class="field">
              <span>Attach Completed Work File (Optional)</span>
              <input type="file" id="submitFileInput" />
            </label>
            <button class="btn btn-work" type="submit">Mark Task Complete</button>
          </div>
        </form>
      `;
    } else if (g.status === "completed") {
      actionHtml = `
        <div class="detail-section">
          <h4>Freelancer Submission</h4>
          <p>${escapeHtml(g.submission_notes || "Task marked complete.")}</p>
          ${g.submission_url ? `<p class="small"><strong>Link:</strong> <a href="${escapeHtml(g.submission_url)}" target="_blank" rel="noopener">${escapeHtml(g.submission_url)}</a></p>` : ""}
          ${g.submission_file_path ? `<p class="small"><strong>Attachment:</strong> <a href="${escapeHtml(g.submission_file_path)}" target="_blank">${escapeHtml(g.submission_file_name)}</a></p>` : ""}
          ${
            isOwnerOrAdmin
              ? `
                <div class="portal-cta-row" style="margin-top:0.75rem">
                  <button class="btn btn-work btn-sm" type="button" onclick="reviewGigAction(${g.id}, 'approve')">Approve &amp; Finalize</button>
                  <button class="btn btn-ghost btn-sm" type="button" onclick="reviewGigAction(${g.id}, 'revise')">Request Revision</button>
                </div>
              `
              : `<p class="small muted">Waiting for ${escapeHtml(g.poster_name)} or Admin to review.</p>`
          }
        </div>
      `;
    } else if (g.status === "approved") {
      actionHtml = `
        <div class="detail-section">
          <h4>Approved Deliverable</h4>
          <p>${escapeHtml(g.submission_notes || "Completed and approved.")}</p>
          ${g.submission_url ? `<p class="small"><strong>Link:</strong> <a href="${escapeHtml(g.submission_url)}" target="_blank" rel="noopener">${escapeHtml(g.submission_url)}</a></p>` : ""}
          ${g.submission_file_path ? `<p class="small"><strong>File:</strong> <a href="${escapeHtml(g.submission_file_path)}" target="_blank">${escapeHtml(g.submission_file_name)}</a></p>` : ""}
        </div>
      `;
    }

    const canChatPoster = g.posted_by_id !== state.user.id;
    const canChatAssignee = g.assigned_to_id && g.assigned_to_id !== state.user.id;

    $("gigModalBody").innerHTML = `
      <div class="gig-card-top">
        <span class="status-pill status-${escapeHtml(g.status)}">${escapeHtml(statusLabel(g.status))}</span>
        <span class="gig-budget">${formatCurrency(g.budget)}</span>
      </div>
      <h2 style="margin:0.5rem 0 0.25rem">${escapeHtml(g.title)}</h2>
      <p class="muted small">
        ${escapeHtml(g.category)} • Posted by <strong>${escapeHtml(g.poster_name)}</strong> (${escapeHtml(roleLabel(g.posted_by_role))})
        ${g.deadline ? ` • Deadline: ${escapeHtml(g.deadline)}` : ""}
      </p>

      <div class="detail-section">
        <h4>Summary</h4>
        <p style="margin:0">${escapeHtml(g.description)}</p>
      </div>

      <div class="detail-section">
        <h4>Work Details &amp; Instructions</h4>
        <pre class="detail-pre">${escapeHtml(g.work_details)}</pre>
      </div>

      ${g.deliverables ? `<div class="detail-section"><h4>Expected Deliverables</h4><pre class="detail-pre">${escapeHtml(g.deliverables)}</pre></div>` : ""}
      ${g.attachment_path ? `<div class="detail-section"><h4>Uploaded Specification File</h4><a href="${escapeHtml(g.attachment_path)}" target="_blank">📎 ${escapeHtml(g.attachment_name)}</a></div>` : ""}

      ${actionHtml}

      <div class="portal-cta-row" style="margin-top:1rem">
        ${canChatPoster ? `<button class="btn btn-primary btn-sm" type="button" onclick="openGigChat(${g.posted_by_id}, ${g.id})">💬 Chat with ${escapeHtml(g.poster_name)}</button>` : ""}
        ${canChatAssignee ? `<button class="btn btn-primary btn-sm" type="button" onclick="openGigChat(${g.assigned_to_id}, ${g.id})">💬 Chat with ${escapeHtml(g.assignee_name)}</button>` : ""}
        ${isOwnerOrAdmin ? `<button class="btn btn-danger btn-sm" type="button" onclick="deleteGigAction(${g.id})">Delete Gig</button>` : ""}
      </div>
    `;

    const form = $("completeTaskForm");
    if (form) {
      form.onsubmit = async (e) => {
        e.preventDefault();
        try {
          let fileData = { attachment_name: "", attachment_path: "" };
          const fileInput = $("submitFileInput");
          if (fileInput && fileInput.files[0]) {
            fileData = await uploadSelectedFile(fileInput.files[0]);
          }
          await api(`/api/gigs/${g.id}/complete`, {
            method: "POST",
            body: {
              submission_notes: $("submitNotesInput").value,
              submission_url: $("submitUrlInput").value,
              submission_file_name: fileData.attachment_name,
              submission_file_path: fileData.attachment_path,
            },
          });
          closeModal("gigModal");
          toast("Task marked as completed and submitted!", "success");
          loadWorkspaceData();
        } catch (err) {
          toast(err.message, "error");
        }
      };
    }

    openModal("gigModal");
  } catch (err) {
    toast(err.message, "error");
  }
}

async function acceptGigAction(gigId, fromModal = false) {
  try {
    const res = await api(`/api/gigs/${gigId}/accept`, { method: "POST" });
    if (fromModal) closeModal("gigModal");
    toast("Gig accepted! A gig chat room has been opened.", "success");
    await loadWorkspaceData();
    await loadConversations();
    if (res.gig?.conversation_id) {
      state.activeConvId = res.gig.conversation_id;
    }
  } catch (err) {
    toast(err.message, "error");
  }
}

async function reviewGigAction(gigId, decision) {
  let note = "";
  if (decision === "revise") {
    note = window.prompt("Enter revision feedback for the freelancer:", "Please adjust the final layout spacing.") || "";
    if (!note.trim()) return;
  }
  try {
    await api(`/api/gigs/${gigId}/review`, {
      method: "POST",
      body: { decision, note },
    });
    closeModal("gigModal");
    toast(decision === "approve" ? "Gig approved!" : "Revision requested.", "success");
    loadWorkspaceData();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function deleteGigAction(gigId) {
  if (!window.confirm("Delete this gig?")) return;
  try {
    await api(`/api/gigs/${gigId}`, { method: "DELETE" });
    closeModal("gigModal");
    toast("Gig deleted");
    loadWorkspaceData();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function openGigChat(targetUserId, gigId = null) {
  try {
    const res = await api("/api/conversations", {
      method: "POST",
      body: { target_user_id: targetUserId, gig_id: gigId },
    });
    closeModal("gigModal");
    closeModal("newChatModal");
    state.activeConvId = res.conversation.id;
    setView("chat");
  } catch (err) {
    toast(err.message, "error");
  }
}

// ------------------------------------------------------------------
// Chat Page
// ------------------------------------------------------------------
async function loadConversations() {
  if (!state.user) return;
  try {
    const scope = state.user.role === "admin" ? state.chatScope : "mine";
    const res = await api(`/api/conversations?scope=${scope}`);
    state.conversations = res.conversations || [];
    $("chatCountBadge").textContent = state.conversations.length;
    renderConversationList();

    if (state.currentView === "chat") {
      if (!state.activeConvId && state.conversations.length > 0) {
        selectConversation(state.conversations[0].id);
      } else if (state.activeConvId) {
        const active = state.conversations.find((c) => c.id === state.activeConvId);
        if (active) {
          renderChatHeader(active);
          pollNewMessages();
        }
      }
    }
  } catch (err) {
    // quiet on background poll
  }
}

function renderConversationList() {
  const q = ($("chatSearchInput").value || "").trim().toLowerCase();
  const filtered = state.conversations.filter((c) => {
    if (!q) return true;
    return `${c.title} ${c.peer_name} ${c.last_message || ""}`.toLowerCase().includes(q);
  });

  if (!filtered.length) {
    $("conversationList").innerHTML = `<div class="muted small" style="padding:1rem;text-align:center">No conversations yet. Click <strong>+ New Chat</strong> to start messaging.</div>`;
    return;
  }

  $("conversationList").innerHTML = filtered
    .map((c) => {
      const displayPeer = state.chatScope === "all" && state.user.role === "admin"
        ? `${c.a_name} ↔ ${c.b_name}`
        : c.peer_name;
      return `
        <button class="conv-item ${c.id === state.activeConvId ? "active" : ""}" type="button" onclick="selectConversation(${c.id})">
          <div class="avatar-circle" style="background:${escapeHtml(c.peer_color || "#4f46e5")}">${escapeHtml(initials(c.peer_name))}</div>
          <div class="conv-meta">
            <div class="conv-top">
              <strong>${escapeHtml(displayPeer)}</strong>
              <span class="role-chip small role-${escapeHtml(c.peer_role)}">${escapeHtml(c.peer_role)}</span>
            </div>
            <div class="conv-title">${escapeHtml(c.title)}</div>
            <div class="conv-preview">${escapeHtml(c.last_message || "No messages yet")}</div>
          </div>
        </button>
      `;
    })
    .join("");
}

function renderChatHeader(conv) {
  $("chatEmptyState").classList.add("hidden");
  $("chatActivePane").classList.remove("hidden");
  $("chatPeerAvatar").textContent = initials(conv.peer_name);
  $("chatPeerAvatar").style.background = conv.peer_color || "#4f46e5";
  $("chatPeerName").textContent = conv.peer_name;
  $("chatPeerRole").textContent = roleLabel(conv.peer_role);
  $("chatPeerRole").className = `role-chip small role-${conv.peer_role}`;
  $("chatContextLine").textContent = conv.gig_id
    ? `${conv.title} • Status: ${statusLabel(conv.gig_status)}`
    : conv.title;

  const gigBtn = $("chatViewGigBtn");
  if (conv.gig_id) {
    gigBtn.classList.remove("hidden");
    gigBtn.onclick = () => openGigModal(conv.gig_id);
  } else {
    gigBtn.classList.add("hidden");
  }
}

async function selectConversation(convId) {
  state.activeConvId = convId;
  state.messages = [];
  state.lastMessageId = 0;
  renderConversationList();

  const conv = state.conversations.find((c) => c.id === convId);
  if (conv) renderChatHeader(conv);

  try {
    const res = await api(`/api/conversations/${convId}/messages`);
    state.messages = res.messages || [];
    state.lastMessageId = state.messages.length ? state.messages[state.messages.length - 1].id : 0;
    renderMessages(true);
  } catch (err) {
    toast(err.message, "error");
  }
}

async function pollNewMessages() {
  if (!state.activeConvId || !state.user || state.currentView !== "chat") return;
  try {
    const res = await api(`/api/conversations/${state.activeConvId}/messages?after_id=${state.lastMessageId}`);
    const incoming = res.messages || [];
    if (incoming.length > 0) {
      state.messages.push(...incoming);
      state.lastMessageId = state.messages[state.messages.length - 1].id;
      renderMessages(true);
    }
  } catch {
    // ignore transient poll error
  }
}

function renderMessages(scrollToBottom = false) {
  const box = $("chatMessagesList");
  if (!state.messages.length) {
    box.innerHTML = `<div class="muted small" style="text-align:center;margin:auto">Say hello! Start collaborating here.</div>`;
    return;
  }

  box.innerHTML = state.messages
    .map((m) => {
      const kind = m.message_type === "system" ? "system" : m.sender_id === state.user.id ? "mine" : "theirs";
      const fileHtml = m.attachment_path
        ? `<a class="msg-attachment" href="${escapeHtml(m.attachment_path)}" target="_blank">📎 ${escapeHtml(m.attachment_name || "Attachment")}</a>`
        : "";
      return `
        <div class="msg-row ${kind}">
          ${kind !== "system" ? `<div class="msg-sender-label">${escapeHtml(m.sender_name)} (${escapeHtml(m.sender_role)})</div>` : ""}
          <div class="msg-bubble">${escapeHtml(m.content)}${fileHtml}</div>
          <div class="msg-time">${formatTime(m.created_at)}</div>
        </div>
      `;
    })
    .join("");

  if (scrollToBottom) {
    box.scrollTop = box.scrollHeight;
  }
}

function startChatPolling() {
  stopChatPolling();
  state.pollTimer = setInterval(() => {
    if (state.currentView === "chat" && state.user) {
      pollNewMessages();
      loadConversations();
    }
  }, 2200);
}

function stopChatPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

// ------------------------------------------------------------------
// Directory & New Chat Picker
// ------------------------------------------------------------------
async function loadDirectory() {
  try {
    const res = await api("/api/users");
    const isAdmin = state.user.role === "admin";
    $("directoryHeading").textContent = isAdmin
      ? "All Profiles (Admin, Clients & Freelancers)"
      : "Clients & Freelancers";
    const users = (res.users || []).filter((u) => isAdmin || u.id !== state.user.id);
    $("directoryGrid").innerHTML = users
      .map(
        (u) => `
          <article class="person-card">
            <div class="person-head">
              <div class="avatar-circle" style="background:${escapeHtml(u.avatar_color)}">${escapeHtml(initials(u.name))}</div>
              <div>
                <strong>${escapeHtml(u.name)}</strong>
                <div><span class="role-chip small role-${escapeHtml(u.role)}">${escapeHtml(roleLabel(u.role))}</span></div>
              </div>
            </div>
            <div class="small"><strong>${escapeHtml(u.title)}</strong></div>
            <div class="small muted">${escapeHtml(u.bio || u.skills || "Active member on GigBridge")}</div>
            ${
              u.id === state.user.id
                ? `<span class="small muted">Your Active Profile</span>`
                : `<button class="btn btn-primary btn-sm" type="button" onclick="openGigChat(${u.id}, null)">💬 Message ${escapeHtml(u.name)}</button>`
            }
          </article>
        `
      )
      .join("");
  } catch (err) {
    toast(err.message, "error");
  }
}

async function openNewChatPicker() {
  try {
    const res = await api("/api/users");
    const users = (res.users || []).filter((u) => u.id !== state.user.id);
    $("newChatUserList").innerHTML = users
      .map(
        (u) => `
          <button class="user-pick-btn" type="button" onclick="openGigChat(${u.id}, null)">
            <div class="person-head">
              <div class="avatar-circle" style="background:${escapeHtml(u.avatar_color)}">${escapeHtml(initials(u.name))}</div>
              <div>
                <strong>${escapeHtml(u.name)}</strong>
                <div class="small muted">${escapeHtml(u.title)}</div>
              </div>
            </div>
            <span class="role-chip small role-${escapeHtml(u.role)}">${escapeHtml(roleLabel(u.role))}</span>
          </button>
        `
      )
      .join("");
    openModal("newChatModal");
  } catch (err) {
    toast(err.message, "error");
  }
}

// ------------------------------------------------------------------
// Event Wiring
// ------------------------------------------------------------------
function bindEvents() {
  $("brandBtn").onclick = () => setView(state.user ? "workspace" : "entry");
  $("enterHireBtn").onclick = () => openAuthModal("client", "login");
  $("enterWorkBtn").onclick = () => openAuthModal("freelancer", "login");
  $("demoHireBtn").onclick = () => loginDemo("client");
  $("demoWorkBtn").onclick = () => loginDemo("freelancer");
  $("authQuickDemoBtn").onclick = () => loginDemo($("authRoleInput").value);
  $("backToGigsBtn").onclick = () => setView("workspace");
  $("newChatBtn").onclick = openNewChatPicker;

  document.querySelectorAll(".nav-link").forEach((btn) => {
    btn.onclick = () => setView(btn.dataset.view);
  });

  document.querySelectorAll("[data-close-modal]").forEach((el) => {
    el.onclick = () => closeModal(el.dataset.closeModal);
  });

  document.querySelectorAll(".auth-tab").forEach((btn) => {
    btn.onclick = () => setAuthTab(btn.dataset.authTab);
  });

  $("authForm").onsubmit = async (e) => {
    e.preventDefault();
    const mode = $("authForm").dataset.mode || "login";
    const role = $("authRoleInput").value;
    try {
      if (mode === "register") {
        const res = await api("/api/auth/register", {
          method: "POST",
          body: {
            name: $("authNameInput").value,
            email: $("authEmailInput").value,
            password: $("authPasswordInput").value,
            role,
            title: $("authTitleInput").value,
            skills: $("authSkillsInput").value,
          },
        });
        await completeLogin(res);
      } else {
        const res = await api("/api/auth/login", {
          method: "POST",
          body: {
            email: $("authEmailInput").value,
            password: $("authPasswordInput").value,
          },
        });
        await completeLogin(res);
      }
    } catch (err) {
      toast(err.message, "error");
    }
  };

  $("gigSearchInput").oninput = renderGigsGrid;
  $("gigCategoryFilter").onchange = renderGigsGrid;
  $("chatSearchInput").oninput = renderConversationList;

  document.querySelectorAll(".scope-btn").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".scope-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.chatScope = btn.dataset.scope;
      loadConversations();
    };
  });

  $("gigAttachmentInput").onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) {
      state.pendingGigFile = null;
      $("gigAttachmentStatus").textContent = "No file selected";
      return;
    }
    $("gigAttachmentStatus").textContent = `Uploading ${file.name}...`;
    try {
      state.pendingGigFile = await uploadSelectedFile(file);
      $("gigAttachmentStatus").textContent = `Attached: ${state.pendingGigFile.attachment_name}`;
    } catch (err) {
      state.pendingGigFile = null;
      $("gigAttachmentStatus").textContent = "Upload failed";
      toast(err.message, "error");
    }
  };

  $("uploadGigForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/gigs", {
        method: "POST",
        body: {
          title: $("gigTitleInput").value,
          category: $("gigCategoryInput").value,
          budget: Number($("gigBudgetInput").value || 0),
          deadline: $("gigDeadlineInput").value,
          skills_required: $("gigSkillsInput").value,
          description: $("gigDescInput").value,
          work_details: $("gigDetailsInput").value,
          deliverables: $("gigDeliverablesInput").value,
          attachment_name: state.pendingGigFile?.attachment_name || "",
          attachment_path: state.pendingGigFile?.attachment_path || "",
        },
      });
      $("uploadGigForm").reset();
      state.pendingGigFile = null;
      $("gigAttachmentStatus").textContent = "No file selected";
      toast("Gig published to marketplace!", "success");
      state.gigFilter = "mine";
      setView("workspace");
    } catch (err) {
      toast(err.message, "error");
    }
  };

  $("chatFileInput").onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      state.pendingChatFile = await uploadSelectedFile(file);
      const chip = $("chatPendingFile");
      chip.classList.remove("hidden");
      chip.innerHTML = `📎 ${escapeHtml(state.pendingChatFile.attachment_name)} <button type="button" style="border:none;background:none;cursor:pointer" onclick="clearPendingChatFile()">✕</button>`;
    } catch (err) {
      toast(err.message, "error");
    }
  };

  $("chatComposerForm").onsubmit = async (e) => {
    e.preventDefault();
    if (!state.activeConvId) return;
    const text = $("chatMessageInput").value.trim();
    if (!text && !state.pendingChatFile) return;

    try {
      const res = await api(`/api/conversations/${state.activeConvId}/messages`, {
        method: "POST",
        body: {
          content: text,
          attachment_name: state.pendingChatFile?.attachment_name || "",
          attachment_path: state.pendingChatFile?.attachment_path || "",
        },
      });
      $("chatMessageInput").value = "";
      clearPendingChatFile();
      state.messages.push(res.message);
      state.lastMessageId = res.message.id;
      renderMessages(true);
      loadConversations();
    } catch (err) {
      toast(err.message, "error");
    }
  };
}

function clearPendingChatFile() {
  state.pendingChatFile = null;
  $("chatFileInput").value = "";
  $("chatPendingFile").classList.add("hidden");
  $("chatPendingFile").innerHTML = "";
}

async function bootstrap() {
  bindEvents();
  if (state.token) {
    try {
      const res = await api("/api/auth/me");
      state.user = res.user;
      renderTopbar();
      configureRoleDefaults();
      setView("workspace");
      loadConversations();
      return;
    } catch {
      sessionStorage.removeItem(TOKEN_KEY);
      state.token = "";
    }
  }
  renderTopbar();
  setView("entry");
  if (window.location.pathname === "/admin") {
    openAuthModal("admin", "login");
  }
}

bootstrap();
