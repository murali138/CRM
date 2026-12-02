/**
 * SquareFeet CRM — Frontend Application Client
 * Real Estate Leads, Telecalling, One-Tap Calling & Follow-up Scheduling
 */

const state = {
  token: localStorage.getItem("squarefeet_token") || localStorage.getItem("telecall_token") || "",
  currentUser: null,
  activeTab: "telecalling",
  callStatusFilter: "",
  searchQuery: "",
  visibleLeadsLimit: 40,

  leads: [],
  agents: [],
  followups: [],
  stats: {}
};

let _searchDebounceTimer = null;

// =============================================================================
// INITIALIZATION
// =============================================================================
document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  setupEventListeners();

  if (state.token) {
    try {
      // Single-roundtrip auth + data bootstrap
      let res = null;
      try {
        res = await fetchApi("/api/telecalling/bootstrap?with_auth=1");
      } catch {
        // Fallback for older servers without /bootstrap
        const me = await fetchApi("/api/auth/me");
        if (me.authenticated && me.user) {
          state.currentUser = me.user;
          showApp();
          return;
        }
      }

      if (res && res.authenticated && res.user) {
        state.currentUser = res.user;
        state.leads = res.leads || [];
        state.stats = res.stats || {};
        state.followups = res.followups || [];
        state.agents = res.agents || [];
        showApp({ skipFetch: true });

        const urlParams = new URLSearchParams(window.location.search);
        const targetTab = urlParams.get("tab");
        if (targetTab) switchTab(targetTab);
        if (urlParams.get("modal") === "call") {
          setTimeout(() => openUpdateCallModal(state.leads[0]?.id || 1), 150);
        } else if (urlParams.get("modal") === "edit") {
          setTimeout(() => openEditLeadModal(state.leads[0]?.id || 1), 150);
        }
        return;
      }
    } catch {
      // Token invalid or expired
    }
  }

  showLogin();
});

function showLogin() {
  state.token = "";
  state.currentUser = null;
  localStorage.removeItem("squarefeet_token");
  localStorage.removeItem("telecall_token");
  document.getElementById("loginOverlay").classList.remove("hidden");
  document.getElementById("appContainer").classList.add("hidden");
}

function showApp(options = {}) {
  document.getElementById("loginOverlay").classList.add("hidden");
  document.getElementById("appContainer").classList.remove("hidden");

  // User badge in topbar & sidebar
  const u = state.currentUser;
  const isAdmin = u.role === "admin";

  document.getElementById("userDisplayName").textContent = u.full_name;
  document.getElementById("userRoleLabel").textContent = isAdmin ? "Administrator" : "Telecaller Agent";
  document.getElementById("userRoleBadge").textContent = u.role.toUpperCase();
  document.getElementById("userAvatar").textContent = u.full_name ? u.full_name[0].toUpperCase() : "U";

  // Toggle admin-only elements visibility
  document.querySelectorAll(".admin-only").forEach(el => {
    if (isAdmin) {
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  });

  const callingLabel = document.getElementById("navCallingLabel");
  if (callingLabel) {
    callingLabel.textContent = isAdmin ? "All Leads Roster" : "My Calling Queue";
  }

  const mobPill = document.getElementById("mobileRolePill");
  if (mobPill) {
    mobPill.textContent = isAdmin ? "ADMIN" : "AGENT";
  }

  const mobCallingLabel = document.getElementById("mobNavCallingLabel");
  if (mobCallingLabel) {
    mobCallingLabel.textContent = isAdmin ? "All Leads" : "Queue";
  }

  if (options.skipFetch) {
    updateHeaderCounters();
    populateAgentDropdowns();
    renderCurrentTab();
  } else {
    refreshAllData();
  }
}

function setupEventListeners() {
  // Navigation tabs (Sidebar)
  document.querySelectorAll(".sidebar-nav .nav-item").forEach(btn => {
    btn.addEventListener("click", () => {
      const tab = btn.getAttribute("data-tab");
      if (tab) switchTab(tab);
    });
  });

  const handleSearchInput = (value, mirrorId) => {
    const mirror = document.getElementById(mirrorId);
    if (mirror) mirror.value = value;
    clearTimeout(_searchDebounceTimer);
    _searchDebounceTimer = setTimeout(() => {
      state.searchQuery = value.toLowerCase().trim();
      state.visibleLeadsLimit = 40;
      renderCurrentTab();
    }, 120);
  };

  // Global search input (Desktop)
  const searchInput = document.getElementById("globalSearchInput");
  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      handleSearchInput(e.target.value, "mobileSearchInput");
    });
  }

  // Mobile search input
  const mobSearch = document.getElementById("mobileSearchInput");
  if (mobSearch) {
    mobSearch.addEventListener("input", (e) => {
      handleSearchInput(e.target.value, "globalSearchInput");
    });
  }

  // Telecalling status filter pills
  document.querySelectorAll("#telecallingStatusFilters .pill").forEach(pill => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#telecallingStatusFilters .pill").forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      state.callStatusFilter = pill.getAttribute("data-call-status");
      state.visibleLeadsLimit = 40;
      renderTelecallingQueue();
    });
  });

  // Theme Toggle
  const themeBtn = document.getElementById("themeToggleBtn");
  if (themeBtn) {
    themeBtn.addEventListener("click", toggleTheme);
  }

  // Modal overlay click to close
  document.querySelectorAll(".modal-overlay").forEach(overlay => {
    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) {
        overlay.classList.remove("open");
      }
    });
  });
}

// =============================================================================
// AUTHENTICATION
// =============================================================================
async function handleLogin(e) {
  e.preventDefault();
  const username = document.getElementById("loginUsername").value.trim();
  const password = document.getElementById("loginPassword").value.trim();

  try {
    const res = await fetchApi("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });

    state.token = res.token;
    state.currentUser = res.user;
    localStorage.setItem("squarefeet_token", res.token);
    localStorage.setItem("telecall_token", res.token);
    showToast(`Welcome back, ${res.user.full_name}!`, "success");
    showApp();
  } catch (err) {
    showToast(`Login failed: ${err.message}`, "error");
  }
}

async function handleLogout() {
  try {
    await fetchApi("/api/auth/logout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: state.token })
    });
  } catch {
    // Ignore network error on logout
  }
  state.token = "";
  state.currentUser = null;
  localStorage.removeItem("squarefeet_token");
  localStorage.removeItem("telecall_token");
  showToast("Logged out successfully.", "info");
  showLogin();
}

// =============================================================================
// DATA FETCHING & API HELPERS
// =============================================================================
function getApiBaseUrl() {
  // If served over standard HTTP/HTTPS, use relative endpoints
  if (window.location.protocol.startsWith("http")) {
    return "";
  }
  // When running locally under file:// in Android APK:
  let server = localStorage.getItem("squarefeet_server_url") || localStorage.getItem("telecall_server_url");
  if (server && (server.includes("lhr.life") || server.includes("192.168.1.11") || server.includes("10.44.134.189") || server.includes("localhost"))) {
    localStorage.removeItem("squarefeet_server_url");
    localStorage.removeItem("telecall_server_url");
    server = null;
  }
  if (!server && window.AndroidApp && typeof window.AndroidApp.getServerUrl === "function") {
    try {
      server = window.AndroidApp.getServerUrl();
    } catch (e) {
      console.warn("Could not read serverUrl from Android bridge:", e);
    }
  }
  if (!server || server.includes("lhr.life") || server.includes("192.168.1.11") || server.includes("10.44.134.189")) {
    server = "https://squarefeet-crm.onrender.com";
  }
  return server.replace(/\/+$/, "");
}

async function fetchApi(url, options = {}) {
  const headers = options.headers || {};
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  options.headers = headers;

  const baseUrl = getApiBaseUrl();
  const fullUrl = url.startsWith("http://") || url.startsWith("https://")
    ? url
    : (baseUrl ? `${baseUrl}${url.startsWith("/") ? "" : "/"}${url}` : url);

  let res;
  try {
    res = await fetch(fullUrl, options);
  } catch (netErr) {
    // If in Android APK, fall back to native Java HTTP bridge (bypasses WebView CORS/file policies)
    if (window.AndroidApp && typeof window.AndroidApp.executeHttp === "function") {
      try {
        const method = options.method || "GET";
        const bodyStr = options.body ? (typeof options.body === "string" ? options.body : JSON.stringify(options.body)) : "";
        const rawJson = window.AndroidApp.executeHttp(fullUrl, method, bodyStr, state.token || "");
        const parsed = JSON.parse(rawJson);
        if (parsed.statusCode >= 200 && parsed.statusCode < 300) {
          return parsed.data;
        } else if (parsed.statusCode > 0) {
          throw new Error(parsed.data?.error || `HTTP ${parsed.statusCode}`);
        } else {
          throw new Error(parsed.error || "Connection refused");
        }
      } catch (nativeErr) {
        const targetHost = baseUrl || window.location.origin;
        throw new Error(
          `Cannot connect to CRM server at ${targetHost} (${nativeErr.message}). Check Wi-Fi connection or tap ⚙️ to set server IP.`
        );
      }
    }

    const targetHost = baseUrl || window.location.origin;
    throw new Error(
      `Cannot connect to server at ${targetHost}. Please check your Wi-Fi connection (PC IP: 10.44.134.189:8050) or tap ⚙️ to configure IP.`
    );
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: "Request failed" }));
    throw new Error(err.error || `HTTP ${res.status}`);
  }
  return res.json();
}

let _activeRefreshId = 0;

function recalculateLocalDerivedState() {
  const leads = state.leads || [];
  state.followups = leads
    .filter(l => Boolean(l.followup_datetime))
    .sort((a, b) => String(a.followup_datetime).localeCompare(String(b.followup_datetime)));

  let newCount = 0, connCount = 0, intCount = 0, notIntCount = 0, totalCalls = 0;
  for (let i = 0; i < leads.length; i++) {
    const l = leads[i];
    if (l.status === "New") newCount++;
    else if (l.status === "Connected") connCount++;
    else if (l.status === "Interested") intCount++;
    else if (l.status === "Not Interested") notIntCount++;
    totalCalls += Number(l.call_count || 0);
  }
  state.stats = {
    total_leads: leads.length,
    new_leads: newCount,
    connected_leads: connCount,
    interested_leads: intCount,
    not_interested_leads: notIntCount,
    total_calls: totalCalls,
    scheduled_followups: state.followups.length
  };
}

async function refreshAllData(options = {}) {
  const refreshId = ++_activeRefreshId;
  try {
    let data;
    try {
      data = await fetchApi("/api/telecalling/bootstrap");
    } catch {
      const [leads, stats, followups, agents] = await Promise.all([
        fetchApi("/api/telecalling/leads"),
        fetchApi("/api/telecalling/stats"),
        fetchApi("/api/telecalling/followups"),
        fetchApi("/api/agents")
      ]);
      data = { leads, stats, followups, agents };
    }

    if (refreshId !== _activeRefreshId) return;

    state.leads = data.leads || [];
    state.stats = data.stats || {};
    state.followups = data.followups || [];
    state.agents = data.agents || [];

    updateHeaderCounters();
    populateAgentDropdowns();
    renderCurrentTab();
  } catch (err) {
    console.error("Failed to load data:", err);
    if (!options.silent) {
      showToast("Error loading portal data.", "error");
    }
  }
}

function updateHeaderCounters() {
  const countLeads = document.getElementById("navLeadsCount");
  const countFollow = document.getElementById("navFollowupsCount");
  if (countLeads) countLeads.textContent = state.leads.length;
  if (countFollow) countFollow.textContent = state.followups.length;

  // Mobile bottom nav badges
  const mobLeads = document.getElementById("mobNavLeadsCount");
  const mobFollow = document.getElementById("mobNavFollowupsCount");
  if (mobLeads) mobLeads.textContent = state.leads.length;
  if (mobFollow) mobFollow.textContent = state.followups.length;

  const s = state.stats;
  if (s) {
    const setT = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
    setT("statTotalLeads", s.total_leads || 0);
    setT("statNewLeads", s.new_leads || 0);
    setT("statConnectedLeads", s.connected_leads || 0);
    setT("statInterestedLeads", s.interested_leads || 0);
    setT("statNotInterestedLeads", s.not_interested_leads || 0);
    setT("statFollowupsScheduled", s.scheduled_followups || 0);
  }
}

function populateAgentDropdowns() {
  const optionsHtml = `<option value="">⚡ Auto Assign to Next Available Agent</option>` +
    state.agents.map(a => `<option value="${a.id}">${escapeHtml(a.full_name)} (@${a.username})</option>`).join("");

  const newSelect = document.getElementById("newLeadAgentSelect");
  if (newSelect) newSelect.innerHTML = optionsHtml;

  const editSelect = document.getElementById("editLeadAgentSelect");
  if (editSelect) editSelect.innerHTML = optionsHtml;
}

// =============================================================================
// TAB NAVIGATION
// =============================================================================
function switchTab(tabName) {
  state.activeTab = tabName;

  // Sidebar desktop tabs
  document.querySelectorAll(".sidebar-nav .nav-item").forEach(item => {
    item.classList.toggle("active", item.getAttribute("data-tab") === tabName);
  });

  // Mobile bottom nav tabs
  document.querySelectorAll(".mobile-bottom-nav .mobile-nav-btn").forEach(item => {
    item.classList.toggle("active", item.getAttribute("data-tab") === tabName);
  });

  document.querySelectorAll(".view-panel").forEach(panel => {
    panel.classList.remove("active");
  });

  const targetPanel = document.getElementById("view" + capitalize(tabName));
  if (targetPanel) {
    targetPanel.classList.add("active");
  }

  const titles = {
    telecalling: { title: state.currentUser?.role === 'admin' ? "All Leads Roster" : "My Calling Queue", sub: "One-tap calling, call status updates, and follow-up scheduling" },
    followups: { title: "Scheduled Follow-ups", sub: "Leads with upcoming phone callback commitments" },
    agents: { title: "Agents & Telecallers Roster", sub: "Agent accounts, assigned lead distribution, and call metrics" },
    dashboard: { title: "Lead Calling Dashboard", sub: "Overview of Total Leads, Interested, Not Interested, and Scheduled Follow-ups" }
  };

  const meta = titles[tabName] || { title: capitalize(tabName), sub: "" };
  document.getElementById("pageTitle").textContent = meta.title;
  document.getElementById("pageSubtitle").textContent = meta.sub;

  renderCurrentTab();
}

function renderCurrentTab() {
  switch (state.activeTab) {
    case "telecalling": renderTelecallingQueue(); break;
    case "followups": renderFollowupsTable(); break;
    case "agents": renderAgentsRoster(); break;
    case "dashboard": renderExecutiveDashboard(); break;
  }
}

function filterByCallStatus(status) {
  state.callStatusFilter = status;
  document.querySelectorAll("#telecallingStatusFilters .pill").forEach(p => {
    p.classList.toggle("active", p.getAttribute("data-call-status") === status);
  });
  renderTelecallingQueue();
}

// =============================================================================
// RENDER: TELECALLING QUEUE (CALLING CARDS)
// =============================================================================
function renderTelecallingQueue() {
  const container = document.getElementById("callingCardsContainer");
  if (!container) return;

  let list = state.leads;
  if (state.callStatusFilter) {
    list = list.filter(l => l.status === state.callStatusFilter);
  }
  if (state.searchQuery) {
    const q = state.searchQuery;
    list = list.filter(l => 
      (l.name && l.name.toLowerCase().includes(q)) ||
      (l.phone && l.phone.toLowerCase().includes(q)) ||
      (l.email && l.email.toLowerCase().includes(q)) ||
      (l.company && l.company.toLowerCase().includes(q))
    );
  }

  if (list.length === 0) {
    container.innerHTML = `
      <div class="card" style="text-align: center; padding: 48px 20px;">
        <div style="font-size: 2.2rem; margin-bottom: 8px;">📭</div>
        <h3>No Leads Found in this Queue</h3>
        <p class="text-muted">There are no leads matching your filter. Try switching status or enter a new lead above!</p>
      </div>
    `;
    return;
  }

  const totalFiltered = list.length;
  const displayList = list.slice(0, state.visibleLeadsLimit);
  const remaining = totalFiltered - displayList.length;

  let html = displayList.map(l => {
    const borderCls = getBorderClass(l.status);
    const cleanTel = cleanPhoneNumber(l.phone);
    const hasFollowup = Boolean(l.followup_datetime);

    return `
      <div class="calling-card ${borderCls}">
        <div class="card-top-row">
          <div class="lead-identity">
            <h3>
              <span>${escapeHtml(l.name)}</span>
              ${l.company ? `<span class="lead-company-badge">🏢 ${escapeHtml(l.company)}</span>` : ''}
            </h3>
          </div>
          <div>
            ${state.currentUser?.role === 'admin' ? `
              <span class="lead-assigned-agent">👤 Assigned: ${escapeHtml(l.assigned_agent_name || 'Unassigned')}</span>
            ` : ''}
            <span class="status-badge ${l.status.toLowerCase().replace(' ', '-')}">${l.status}</span>
          </div>
        </div>

        <!-- ONE-TAP CALL & CONTACT ROW -->
        <div class="card-phone-action-row">
          <div class="phone-display">
            <span class="phone-number-text">${escapeHtml(l.phone || 'No phone')}</span>
            ${l.phone ? `
              <a href="tel:${cleanTel}" class="btn-onetap-dial" onclick="trackCallInitiated(${l.id})" title="Tap to call via Phone Dialer">
                📞 Call Now
              </a>
            ` : ''}
          </div>

          ${l.email ? `
            <div class="email-display">
              <a href="mailto:${escapeHtml(l.email)}">✉️ ${escapeHtml(l.email)}</a>
            </div>
          ` : ''}

          <div class="call-meta-stats">
            <span>Calls: <strong>${l.call_count || 0}</strong></span>
            ${l.last_called_at ? ` • <span>Last called: ${formatDate(l.last_called_at)}</span>` : ''}
          </div>
        </div>

        <!-- SCHEDULED FOLLOW-UP NOTIFICATION (IF ANY) -->
        ${hasFollowup ? `
          <div class="card-followup-box">
            <div>
              <strong>📅 Scheduled Follow-up:</strong>
              <span class="followup-time-badge">${escapeHtml(l.followup_datetime)}</span>
            </div>
            <button class="btn btn-sm btn-outline" onclick="openUpdateCallModal(${l.id})">Reschedule ✎</button>
          </div>
        ` : ''}

        <!-- QUICK STATUS BUTTONS -->
        <div class="status-action-row">
          <span class="status-row-label">Update Status:</span>
          <button class="btn-status-pill ${l.status === 'New' ? 'active new' : ''}" onclick="quickUpdateStatus(${l.id}, 'New')">
            ⚪ New
          </button>
          <button class="btn-status-pill ${l.status === 'Connected' ? 'active connected' : ''}" onclick="openUpdateCallModal(${l.id}, 'Connected')">
            🔵 Connected
          </button>
          <button class="btn-status-pill ${l.status === 'Interested' ? 'active interested' : ''}" onclick="openUpdateCallModal(${l.id}, 'Interested')">
            🟢 Interested
          </button>
          <button class="btn-status-pill ${l.status === 'Not Interested' ? 'active not-interested' : ''}" onclick="quickUpdateStatus(${l.id}, 'Not Interested')">
            🔴 Not Interested
          </button>

          <button class="btn btn-sm btn-outline" style="margin-left: auto;" onclick="openUpdateCallModal(${l.id})">
            📅 Schedule Follow-up / Add Notes
          </button>
          ${state.currentUser?.role === 'admin' ? `
            <button class="btn btn-sm btn-outline" style="border-color: #818cf8; color: #a5b4fc; margin-left: 8px;" onclick="openEditLeadModal(${l.id})" title="Admin: Edit lead name, phone, email, or agent">
              ✎ Edit Details
            </button>
            <button class="btn btn-sm btn-outline" style="border-color: rgba(244,63,94,0.4); color: var(--accent-rose); margin-left: 6px;" onclick="handleDeleteLead(${l.id}, '${escapeHtml((l.name || '').replace(/'/g, "\\'"))}')" title="Admin: Delete lead permanently">
              🗑️ Delete
            </button>
          ` : ''}
        </div>

        <!-- AGENT NOTES PREVIEW -->
        ${l.notes ? `
          <div class="card-notes-preview"><strong>Notes:</strong> ${escapeHtml(l.notes)}</div>
        ` : ''}
      </div>
    `;
  }).join("");

  if (remaining > 0) {
    html += `
      <div style="text-align: center; padding: 12px 0;">
        <button type="button" class="btn btn-outline" onclick="loadMoreLeads()">
          Show More Leads (${remaining} remaining)
        </button>
      </div>
    `;
  }

  container.innerHTML = html;
}

function loadMoreLeads() {
  state.visibleLeadsLimit += 40;
  renderTelecallingQueue();
}

function getBorderClass(status) {
  if (status === "Interested") return "interested-border";
  if (status === "Connected") return "connected-border";
  if (status === "Not Interested") return "not-interested-border";
  return "";
}

function cleanPhoneNumber(phone) {
  if (!phone) return "";
  return phone.replace(/[^\d+]/g, "");
}

// =============================================================================
// ADMIN: FAST LEAD ENTRY (WITH AUTO-ASSIGNMENT IF UNASSIGNED)
// =============================================================================
async function handleAdminCreateLead(e) {
  e.preventDefault();
  const name = document.getElementById("newLeadName").value.trim();
  const phone = document.getElementById("newLeadPhone").value.trim();
  const email = document.getElementById("newLeadEmail").value.trim();
  const assignedAgentId = document.getElementById("newLeadAgentSelect").value;

  // Immediate Client-Side Duplicate Check
  const cleanPhone = cleanPhoneNumber(phone);
  const cleanEmail = email ? email.trim().toLowerCase() : "";
  const existing = state.leads.find(l => {
    const p = cleanPhoneNumber(l.phone);
    const phoneMatch = cleanPhone && p && (p === cleanPhone || (p.length >= 10 && cleanPhone.length >= 10 && p.slice(-10) === cleanPhone.slice(-10)));
    const emailMatch = cleanEmail && l.email && l.email.trim().toLowerCase() === cleanEmail;
    return phoneMatch || emailMatch;
  });
  if (existing) {
    showToast(`⚠️ Duplicate prevented: Mobile number already exists (Lead #${existing.id}: "${existing.name}")`, "error");
    return;
  }

  try {
    await fetchApi("/api/telecalling/leads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        phone,
        email,
        assigned_agent_id: assignedAgentId ? parseInt(assignedAgentId) : null,
        status: "New"
      })
    });

    const msg = assignedAgentId
      ? `Lead "${name}" added and assigned!`
      : `Lead "${name}" added and auto-assigned to next available agent!`;
    showToast(msg, "success");
    document.getElementById("adminQuickLeadForm").reset();
    await refreshAllData();
  } catch (err) {
    showToast(`Failed to add lead: ${err.message}`, "error");
  }
}

// =============================================================================
// ADMIN ONLY: EDIT LEAD DETAILS (NAME, PHONE, EMAIL, AGENT)
// =============================================================================
function openEditLeadModal(leadId) {
  if (state.currentUser?.role !== 'admin') {
    showToast("Only Admin is permitted to change lead details.", "error");
    return;
  }
  const lead = state.leads.find(l => String(l.id) === String(leadId));
  if (!lead) {
    showToast("Lead not found.", "error");
    return;
  }

  document.getElementById("editLeadId").value = String(lead.id);
  document.getElementById("editLeadName").value = lead.name || "";
  document.getElementById("editLeadPhone").value = lead.phone || "";
  document.getElementById("editLeadEmail").value = lead.email || "";

  const agentSelect = document.getElementById("editLeadAgentSelect");
  if (agentSelect) {
    agentSelect.value = lead.assigned_agent_id ? String(lead.assigned_agent_id) : "";
  }

  openModal("editLeadModal");
}

async function handleSaveEditLead(e) {
  e.preventDefault();
  if (state.currentUser?.role !== 'admin') {
    showToast("Only Admin is permitted to change lead details.", "error");
    return;
  }

  const leadId = document.getElementById("editLeadId").value;
  if (!leadId) {
    showToast("Please select a valid lead to update.", "error");
    return;
  }

  const name = document.getElementById("editLeadName").value.trim();
  const phone = document.getElementById("editLeadPhone").value.trim();
  const email = document.getElementById("editLeadEmail").value.trim();
  const agentVal = document.getElementById("editLeadAgentSelect").value;
  const assigned_agent_id = agentVal ? parseInt(agentVal, 10) : null;
  const auto_assign = !agentVal;

  // Immediate Client-Side Duplicate Check (excluding current lead)
  const cleanPhone = cleanPhoneNumber(phone);
  const cleanEmail = email ? email.trim().toLowerCase() : "";
  const existing = state.leads.find(l => {
    if (String(l.id) === String(leadId)) return false;
    const p = cleanPhoneNumber(l.phone);
    const phoneMatch = cleanPhone && p && (p === cleanPhone || (p.length >= 10 && cleanPhone.length >= 10 && p.slice(-10) === cleanPhone.slice(-10)));
    const emailMatch = cleanEmail && l.email && l.email.trim().toLowerCase() === cleanEmail;
    return phoneMatch || emailMatch;
  });
  if (existing) {
    showToast(`⚠️ Duplicate prevented: Another lead already uses this mobile/email (Lead #${existing.id}: "${existing.name}")`, "error");
    return;
  }

  try {
    await fetchApi(`/api/telecalling/leads/${leadId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: parseInt(leadId, 10),
        name,
        phone,
        email,
        assigned_agent_id,
        auto_assign
      })
    });

    closeModal("editLeadModal");
    showToast(`Lead "${name}" updated successfully!`, "success");
    await refreshAllData();
  } catch (err) {
    showToast(`Failed to update lead: ${err.message}`, "error");
  }
}

async function handleDeleteLead(leadId, leadName) {
  if (state.currentUser?.role !== 'admin') {
    showToast("Only Admin is permitted to delete leads.", "error");
    return;
  }
  const displayName = leadName || `Lead #${leadId}`;
  showConfirmDialog({
    title: "Delete Lead",
    message: `Are you sure you want to permanently delete "${displayName}"? This action cannot be undone.`,
    icon: "🗑️",
    confirmText: "Yes, Delete Lead",
    isDanger: true,
    onConfirm: async () => {
      const prevLeads = state.leads.slice();
      // Optimistic removal for instant 0ms UI response
      state.leads = state.leads.filter(l => String(l.id) !== String(leadId));
      recalculateLocalDerivedState();
      updateHeaderCounters();
      renderCurrentTab();

      try {
        try {
          await fetchApi(`/api/telecalling/leads/${leadId}`, { method: "DELETE" });
        } catch {
          await fetchApi(`/api/telecalling/leads/${leadId}/delete`, { method: "POST" });
        }
        showToast(`Lead "${displayName}" deleted successfully.`, "success");
        refreshAllData({ silent: true });
      } catch (err) {
        // Rollback on failure
        state.leads = prevLeads;
        recalculateLocalDerivedState();
        updateHeaderCounters();
        renderCurrentTab();
        showToast(`Failed to delete lead: ${err.message}`, "error");
      }
    }
  });
}

async function handleDeleteLeadFromModal() {
  const leadId = document.getElementById("editLeadId")?.value;
  const leadName = document.getElementById("editLeadName")?.value;
  if (!leadId) return;
  closeModal("editLeadModal");
  await handleDeleteLead(leadId, leadName);
}

// =============================================================================
// AGENT: UPDATE CALL OUTCOME & FOLLOW-UP MODAL
// =============================================================================
function openUpdateCallModal(leadId, preselectedStatus = "Connected") {
  const lead = state.leads.find(l => l.id === leadId);
  if (!lead) return;

  document.getElementById("modalCallLeadId").value = lead.id;
  document.getElementById("modalLeadName").textContent = lead.name;
  document.getElementById("modalLeadPhone").textContent = lead.phone || "No phone";
  document.getElementById("modalCallTapLink").href = `tel:${cleanPhoneNumber(lead.phone)}`;

  selectModalStatus(preselectedStatus || lead.status || "Connected");
  document.getElementById("modalFollowupDateTime").value = lead.followup_datetime || "";
  document.getElementById("modalCallNotes").value = "";

  openModal("updateCallModal");
}

function selectModalStatus(status) {
  document.getElementById("modalCallStatusVal").value = status;
  document.querySelectorAll(".status-selector-row .status-btn").forEach(btn => {
    btn.classList.remove("active");
  });

  if (status === "Connected") {
    document.querySelector(".status-selector-row .connected")?.classList.add("active");
  } else if (status === "Interested") {
    document.querySelector(".status-selector-row .interested")?.classList.add("active");
  } else if (status === "Not Interested") {
    document.querySelector(".status-selector-row .not-interested")?.classList.add("active");
  }
}

function setFollowupPreset(preset) {
  const dtInput = document.getElementById("modalFollowupDateTime");
  const now = new Date();

  if (preset === "today_4pm") {
    now.setHours(16, 0, 0, 0);
  } else if (preset === "tomorrow_10am") {
    now.setDate(now.getDate() + 1);
    now.setHours(10, 0, 0, 0);
  } else if (preset === "tomorrow_3pm") {
    now.setDate(now.getDate() + 1);
    now.setHours(15, 0, 0, 0);
  } else if (preset === "next_mon_10am") {
    const daysUntilMon = ((1 + 7 - now.getDay()) % 7) || 7;
    now.setDate(now.getDate() + daysUntilMon);
    now.setHours(10, 0, 0, 0);
  }

  // Format to YYYY-MM-DDTHH:MM for datetime-local input
  const pad = (n) => String(n).padStart(2, '0');
  const formatted = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
  dtInput.value = formatted;
}

async function handleSaveCallStatus(e) {
  e.preventDefault();
  const leadId = document.getElementById("modalCallLeadId").value;
  const status = document.getElementById("modalCallStatusVal").value;
  let followup = document.getElementById("modalFollowupDateTime").value.trim();
  const notes = document.getElementById("modalCallNotes").value.trim();

  // Replace 'T' with space for readable storage
  if (followup.includes("T")) {
    followup = followup.replace("T", " ");
  }

  // Optimistic update for instant UI responsiveness
  const targetLead = state.leads.find(l => String(l.id) === String(leadId));
  const snapshot = targetLead ? { ...targetLead } : null;
  if (targetLead) {
    targetLead.status = status;
    targetLead.followup_datetime = followup;
    targetLead.call_count = (targetLead.call_count || 0) + 1;
    if (notes) {
      const nowStr = new Date().toISOString().slice(0, 16).replace("T", " ");
      targetLead.notes = `[${nowStr} - ${status}]: ${notes}\n${targetLead.notes || ""}`.trim();
    }
    recalculateLocalDerivedState();
    updateHeaderCounters();
    renderCurrentTab();
  }

  closeModal("updateCallModal");
  showToast(`Call status updated to "${status}"!`, "success");

  try {
    await fetchApi(`/api/telecalling/leads/${leadId}/call-status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        status,
        followup_datetime: followup,
        notes
      })
    });
    refreshAllData({ silent: true });
  } catch (err) {
    if (targetLead && snapshot) {
      Object.assign(targetLead, snapshot);
      recalculateLocalDerivedState();
      updateHeaderCounters();
      renderCurrentTab();
    }
    showToast(`Error saving update: ${err.message}`, "error");
  }
}

async function quickUpdateStatus(leadId, status) {
  const targetLead = state.leads.find(l => String(l.id) === String(leadId));
  const snapshot = targetLead ? { ...targetLead } : null;
  if (targetLead) {
    targetLead.status = status;
    targetLead.call_count = (targetLead.call_count || 0) + 1;
    recalculateLocalDerivedState();
    updateHeaderCounters();
    renderCurrentTab();
  }
  showToast(`Status updated to ${status}`, "success");

  try {
    await fetchApi(`/api/telecalling/leads/${leadId}/call-status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status })
    });
    refreshAllData({ silent: true });
  } catch (err) {
    if (targetLead && snapshot) {
      Object.assign(targetLead, snapshot);
      recalculateLocalDerivedState();
      updateHeaderCounters();
      renderCurrentTab();
    }
    showToast(`Failed: ${err.message}`, "error");
  }
}

function trackCallInitiated(leadId) {
  showToast("Initiating dialer... Remember to update call status!", "info");
}

// =============================================================================
// RENDER: SCHEDULED FOLLOW-UPS TABLE
// =============================================================================
function renderFollowupsTable() {
  const tbody = document.getElementById("followupsTableBody");
  if (!tbody) return;

  if (state.followups.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-muted" style="text-align: center; padding: 40px;">No upcoming follow-ups scheduled.</td></tr>`;
    return;
  }

  tbody.innerHTML = state.followups.map(f => {
    const cleanTel = cleanPhoneNumber(f.phone);
    return `
      <tr>
        <td>
          <span style="font-family: 'JetBrains Mono', monospace; font-weight: 800; color: #fbbf24;">
            📅 ${escapeHtml(f.followup_datetime)}
          </span>
        </td>
        <td><strong>${escapeHtml(f.name)}</strong></td>
        <td>
          <a href="tel:${cleanTel}" class="btn-onetap-dial" style="padding: 4px 12px; font-size: 0.8rem;">
            📞 Call ${escapeHtml(f.phone)}
          </a>
        </td>
        <td><a href="mailto:${escapeHtml(f.email)}" style="color: #818cf8;">${escapeHtml(f.email || '—')}</a></td>
        <td><span class="status-badge ${f.status.toLowerCase().replace(' ', '-')}">${f.status}</span></td>
        <td>${escapeHtml(f.assigned_agent_name || 'Unassigned')}</td>
        <td><span style="font-size: 0.8rem; color: var(--text-secondary);">${escapeHtml(f.notes || '—')}</span></td>
        <td class="text-right">
          <button class="btn btn-sm btn-outline" onclick="openUpdateCallModal(${f.id}, '${f.status}')">
            Update Call Outcome
          </button>
          ${state.currentUser?.role === 'admin' ? `
            <button class="btn btn-sm btn-outline" style="border-color: rgba(244,63,94,0.4); color: var(--accent-rose); margin-left: 6px; padding: 4px 8px;" onclick="handleDeleteLead(${f.id}, '${escapeHtml((f.name || '').replace(/'/g, "\\'"))}')" title="Admin: Delete lead">
              🗑️
            </button>
          ` : ''}
        </td>
      </tr>
    `;
  }).join("");
}

// =============================================================================
// RENDER: AGENTS ROSTER (ADMIN ONLY)
// =============================================================================
function renderAgentsRoster() {
  const tbody = document.getElementById("agentsTableBody");
  if (!tbody) return;

  if (state.agents.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-muted" style="text-align: center; padding: 30px;">No agents found. Click "+ Create New Agent Login" to add agents.</td></tr>`;
    return;
  }

  tbody.innerHTML = state.agents.map(a => `
    <tr>
      <td><strong>${escapeHtml(a.full_name)}</strong></td>
      <td><span style="font-family: monospace; color: #818cf8;">@${escapeHtml(a.username)}</span></td>
      <td><span class="status-badge active">${a.role.toUpperCase()}</span></td>
      <td><span class="nav-counter" style="display: inline-block;">${a.assigned_leads_count || 0} leads</span></td>
      <td><strong>${a.total_calls_made || 0} calls</strong></td>
      <td><span style="color: var(--accent-emerald); font-weight: 700;">${a.interested_count || 0} interested</span></td>
      <td>${formatDate(a.created_at)}</td>
      <td class="text-right">
        <button class="btn btn-sm btn-outline" style="color: var(--accent-rose); border-color: rgba(244,63,94,0.3); padding: 4px 10px;" onclick="handleDeleteAgent(${a.id}, '${escapeHtml(a.username)}')">
          🗑️ Remove
        </button>
      </td>
    </tr>
  `).join("");
}

async function handleDeleteAgent(agentId, username) {
  if (state.currentUser?.role !== 'admin') {
    showToast("Only Admin is permitted to remove agents.", "error");
    return;
  }
  showConfirmDialog({
    title: "Remove Telecaller Agent",
    message: `Are you sure you want to remove agent @${username}? Any leads assigned to this agent will become unassigned, but all lead records and call records will remain safe.`,
    icon: "👤",
    confirmText: "Yes, Remove Agent",
    isDanger: true,
    onConfirm: async () => {
      try {
        try {
          await fetchApi(`/api/agents/${agentId}`, { method: "DELETE" });
        } catch {
          await fetchApi(`/api/agents/${agentId}/delete`, { method: "POST" });
        }
        showToast(`Agent @${username} removed successfully.`, "success");
        await refreshAllData();
      } catch (err) {
        showToast(`Failed to remove agent: ${err.message}`, "error");
      }
    }
  });
}

async function handleCreateAgent(e) {
  e.preventDefault();
  const fullName = document.getElementById("newAgentFullName").value.trim();
  const username = document.getElementById("newAgentUsername").value.trim();
  const password = document.getElementById("newAgentPassword").value.trim();

  try {
    await fetchApi("/api/agents", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: fullName,
        username,
        password
      })
    });

    closeModal("addAgentModal");
    document.getElementById("addAgentForm").reset();
    showToast(`Agent account @${username} created successfully!`, "success");
    await refreshAllData();
  } catch (err) {
    showToast(`Failed to create agent: ${err.message}`, "error");
  }
}

// =============================================================================
// RENDER: LEAD PERFORMANCE DASHBOARD (TOTAL LEADS, INTERESTED, NOT INTERESTED, FOLLOW UP)
// =============================================================================
async function renderExecutiveDashboard() {
  try {
    const stats = state.stats || await fetchApi("/api/telecalling/stats");
    const total = stats.total_leads || 0;
    const interested = stats.interested_leads || 0;
    const notInterested = stats.not_interested_leads || 0;
    const followups = stats.scheduled_followups || 0;
    const connected = stats.connected_leads || 0;
    const newLeads = stats.new_leads || 0;

    // 1. Four Primary KPI Metric Cards (strictly avoiding rupees, dollars, or income)
    const setT = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
    setT("dashTotalLeads", total);
    setT("dashInterestedLeads", interested);
    setT("dashNotInterestedLeads", notInterested);
    setT("dashFollowupLeads", followups);

    const intRate = total > 0 ? Math.round((interested / total) * 100) : 0;
    const notIntRate = total > 0 ? Math.round((notInterested / total) * 100) : 0;
    setT("dashInterestedRate", `${intRate}% of total leads`);
    setT("dashNotInterestedRate", `${notIntRate}% of total leads`);

    // 2. Status Bars Breakdown
    const barsContainer = document.getElementById("dashStatusBars");
    if (barsContainer) {
      const statuses = [
        { label: "Interested", count: interested, color: "var(--accent-emerald)" },
        { label: "Not Interested", count: notInterested, color: "var(--accent-rose)" },
        { label: "Follow-up Scheduled", count: followups, color: "#fbbf24" },
        { label: "Connected", count: connected, color: "#38bdf8" },
        { label: "New (Uncalled)", count: newLeads, color: "var(--accent-indigo)" },
      ];

      barsContainer.innerHTML = statuses.map(s => {
        const pct = total > 0 ? Math.round((s.count / total) * 100) : 0;
        return `
          <div>
            <div style="display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 5px;">
              <span style="font-weight: 600; color: var(--text-primary);">${s.label}</span>
              <span style="font-family: 'JetBrains Mono', monospace; font-weight: 700; color: ${s.color};">
                ${s.count} leads (${pct}%)
              </span>
            </div>
            <div style="width: 100%; height: 8px; background: var(--bg-surface); border-radius: 4px; overflow: hidden; border: 1px solid var(--border-color);">
              <div style="width: ${pct}%; height: 100%; background: ${s.color}; border-radius: 4px; transition: width 0.3s ease;"></div>
            </div>
          </div>
        `;
      }).join("");
    }

    // 3. Upcoming Follow-ups Preview List
    const previewContainer = document.getElementById("dashFollowupsPreview");
    if (previewContainer) {
      const topFollowups = (state.followups || []).slice(0, 5);
      if (topFollowups.length === 0) {
        previewContainer.innerHTML = `
          <div style="text-align: center; padding: 24px; color: var(--text-muted); font-size: 0.85rem;">
            No upcoming follow-up callbacks scheduled yet.
          </div>
        `;
      } else {
        previewContainer.innerHTML = topFollowups.map(f => {
          const cleanTel = cleanPhoneNumber(f.phone);
          return `
            <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; background: var(--bg-surface); border: 1px solid var(--border-color); border-radius: var(--radius-md);">
              <div>
                <div style="font-weight: 700; font-size: 0.88rem; color: var(--text-primary);">${escapeHtml(f.name)}</div>
                <div style="font-size: 0.75rem; color: #fbbf24; font-family: 'JetBrains Mono', monospace;">
                  📅 ${escapeHtml(f.followup_datetime)}
                </div>
              </div>
              <a href="tel:${cleanTel}" class="btn-onetap-dial" style="padding: 4px 10px; font-size: 0.78rem;" onclick="trackCallInitiated(${f.id})">
                📞 Call
              </a>
            </div>
          `;
        }).join("");
      }
    }
  } catch (err) {
    console.error("Dashboard render error:", err);
  }
}

// =============================================================================
// HELPERS, MODALS & TOAST
// =============================================================================
function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("open");
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("open");
}

function showConfirmDialog({ title, message, icon = "⚠️", confirmText = "Confirm Delete", isDanger = true, onConfirm }) {
  const modal = document.getElementById("confirmActionModal");
  if (!modal) {
    if (window.confirm(`${title}\n\n${message}`)) {
      if (typeof onConfirm === "function") onConfirm();
    }
    return;
  }

  const iconEl = document.getElementById("confirmModalIcon");
  const titleEl = document.getElementById("confirmModalTitle");
  const msgEl = document.getElementById("confirmModalMessage");
  const actionBtn = document.getElementById("confirmModalActionBtn");
  const cancelBtn = document.getElementById("confirmModalCancelBtn");

  if (iconEl) iconEl.textContent = icon;
  if (titleEl) titleEl.textContent = title;
  if (msgEl) msgEl.textContent = message;

  if (actionBtn) {
    actionBtn.textContent = confirmText;
    if (isDanger) {
      actionBtn.style.background = "var(--accent-rose)";
      actionBtn.style.borderColor = "var(--accent-rose)";
      actionBtn.style.color = "#ffffff";
    } else {
      actionBtn.style.background = "var(--primary-color)";
      actionBtn.style.borderColor = "var(--primary-color)";
      actionBtn.style.color = "#ffffff";
    }
  }

  const cleanup = () => {
    modal.classList.remove("open");
    modal.classList.add("hidden");
    if (actionBtn) actionBtn.onclick = null;
    if (cancelBtn) cancelBtn.onclick = null;
  };

  if (cancelBtn) cancelBtn.onclick = cleanup;
  if (actionBtn) {
    actionBtn.onclick = async () => {
      cleanup();
      if (typeof onConfirm === "function") {
        await onConfirm();
      }
    };
  }

  modal.classList.remove("hidden");
  modal.classList.add("open");
}

async function handleDeleteAllLeads() {
  if (state.currentUser?.role !== 'admin') {
    showToast("Only Admin is permitted to delete all leads.", "error");
    return;
  }
  const count = state.leads ? state.leads.length : 0;
  if (count === 0) {
    showToast("There are no leads in the database to delete.", "info");
    return;
  }
  showConfirmDialog({
    title: "Delete All Leads",
    message: `Are you sure you want to permanently delete ALL ${count} lead(s)? This will wipe all lead records, calling notes, and follow-up tasks. Telecaller agent accounts and the Admin account will NOT be deleted.`,
    icon: "⚠️",
    confirmText: `Yes, Delete All ${count} Leads`,
    isDanger: true,
    onConfirm: async () => {
      try {
        const res = await fetchApi("/api/telecalling/leads/delete-all", { method: "POST" });
        showToast(res.message || `Deleted all ${count} leads successfully.`, "success");
        await refreshAllData();
      } catch (err) {
        showToast(`Failed to delete all leads: ${err.message}`, "error");
      }
    }
  });
}

async function handleResetAllDataAndAgents() {
  if (state.currentUser?.role !== 'admin') {
    showToast("Only Admin is permitted to reset CRM data.", "error");
    return;
  }
  const agentCount = state.agents ? state.agents.length : 0;
  const leadCount = state.leads ? state.leads.length : 0;
  showConfirmDialog({
    title: "Reset All Data & Agents",
    message: `Are you sure you want to completely reset all CRM data? This will permanently delete all ${leadCount} lead(s) and remove all ${agentCount} telecaller agent account(s). Only your Super Administrator account will remain active.`,
    icon: "🚨",
    confirmText: "Yes, Reset Everything",
    isDanger: true,
    onConfirm: async () => {
      try {
        const res = await fetchApi("/api/telecalling/reset-all-data", { method: "POST" });
        showToast(res.message || "All CRM data and agents deleted successfully.", "success");
        await refreshAllData();
      } catch (err) {
        showToast(`Failed to reset data: ${err.message}`, "error");
      }
    }
  });
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;

  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(40px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 3200);
}

function formatDate(dateStr) {
  if (!dateStr) return "—";
  try {
    const parts = dateStr.split(" ")[0].split("-");
    if (parts.length === 3) {
      const d = new Date(parts[0], parts[1] - 1, parts[2]);
      return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
    }
    return dateStr;
  } catch {
    return dateStr;
  }
}

function capitalize(s) {
  if (!s) return "";
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function initTheme() {
  const saved = localStorage.getItem("telecall_theme");
  if (saved === "light") {
    document.body.classList.remove("theme-dark");
    document.body.classList.add("theme-light");
    document.getElementById("themeLabel").textContent = "Light Mode";
  } else {
    document.body.classList.add("theme-dark");
    document.body.classList.remove("theme-light");
    document.getElementById("themeLabel").textContent = "Dark Mode";
  }
}

function toggleTheme() {
  const isDark = document.body.classList.contains("theme-dark");
  if (isDark) {
    document.body.classList.remove("theme-dark");
    document.body.classList.add("theme-light");
    localStorage.setItem("telecall_theme", "light");
    document.getElementById("themeLabel").textContent = "Light Mode";
  } else {
    document.body.classList.add("theme-dark");
    document.body.classList.remove("theme-light");
    localStorage.setItem("telecall_theme", "dark");
    document.getElementById("themeLabel").textContent = "Dark Mode";
  }
}

// =============================================================================
// MOBILE RESPONSIVE UI CONTROLS & ANDROID BACK HANDLER
// =============================================================================
function toggleAdminLeadForm() {
  const box = document.getElementById("adminLeadEntryBox");
  if (box) {
    box.classList.toggle("collapsed");
    const icon = document.getElementById("leadFormToggleIcon");
    if (icon) {
      icon.textContent = box.classList.contains("collapsed") ? "▼" : "▲";
    }
  }
}

function toggleMobileSearchBar() {
  const dropdown = document.getElementById("mobileSearchDropdown");
  if (!dropdown) return;
  dropdown.classList.toggle("hidden");
  if (!dropdown.classList.contains("hidden")) {
    const input = document.getElementById("mobileSearchInput");
    if (input) input.focus();
  }
}

function clearMobileSearch() {
  const mobInput = document.getElementById("mobileSearchInput");
  const gInput = document.getElementById("globalSearchInput");
  if (mobInput) mobInput.value = "";
  if (gInput) gInput.value = "";
  state.searchQuery = "";
  renderCurrentTab();
  const dropdown = document.getElementById("mobileSearchDropdown");
  if (dropdown) dropdown.classList.add("hidden");
}

window.handleAndroidBack = function() {
  // 1. If any modal is open, close it first
  const openModal = document.querySelector(".modal-overlay.open");
  if (openModal) {
    openModal.classList.remove("open");
    return true; // back handled
  }

  // 2. If mobile search dropdown is open, close it
  const mobSearch = document.getElementById("mobileSearchDropdown");
  if (mobSearch && !mobSearch.classList.contains("hidden")) {
    mobSearch.classList.add("hidden");
    return true;
  }

  // 3. If not in telecalling tab, switch to telecalling queue first
  if (state.activeTab !== "telecalling") {
    switchTab("telecalling");
    return true;
  }

  // Return false so Android WebView can minimize or exit app
  return false;
};

function openServerConfig() {
  const input = document.getElementById("configServerUrlInput");
  if (input) {
    let current = localStorage.getItem("squarefeet_server_url") || localStorage.getItem("telecall_server_url");
    if (!current && window.AndroidApp && typeof window.AndroidApp.getServerUrl === "function") {
      try {
        current = window.AndroidApp.getServerUrl();
      } catch {
        // Ignore
      }
    }
    input.value = current || (window.location.protocol.startsWith("http") ? window.location.origin : "http://10.44.134.189:8050");
  }
  openModal("serverConfigModal");
}

function setServerUrlPreset(url) {
  const input = document.getElementById("configServerUrlInput");
  if (input) input.value = url;
}

function saveServerUrlConfig() {
  const input = document.getElementById("configServerUrlInput");
  let url = input ? input.value.trim() : "";
  if (!url) return;
  if (!url.startsWith("http://") && !url.startsWith("https://")) {
    url = "http://" + url;
  }
  url = url.replace(/\/+$/, "");
  localStorage.setItem("squarefeet_server_url", url);
  localStorage.setItem("telecall_server_url", url);

  if (window.AndroidApp && typeof window.AndroidApp.setServerUrl === "function") {
    try {
      window.AndroidApp.setServerUrl(url);
    } catch (e) {
      console.warn("Could not sync serverUrl to Android:", e);
    }
  }

  closeModal("serverConfigModal");
  showToast(`Saved server URL: ${url}`, "info");

  // Attempt to redirect or test
  setTimeout(() => {
    window.location.href = url;
  }, 400);
}

// =============================================================================
// EXCEL / CSV IMPORT & EXPORT (ADMIN ONLY)
// =============================================================================
let importedCsvText = "";

async function exportLeadsToExcel() {
  try {
    showToast("Generating Excel / CSV export...", "info");
    const baseUrl = getApiBaseUrl();
    const url = baseUrl ? `${baseUrl}/api/telecalling/export` : "/api/telecalling/export";
    const res = await fetch(url, {
      headers: {
        "Authorization": `Bearer ${state.token}`
      }
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: "Export failed" }));
      throw new Error(err.error || `HTTP ${res.status}`);
    }

    const blob = await res.blob();
    const downloadUrl = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = downloadUrl;
    const now = new Date();
    const dateStr = now.toISOString().slice(0, 10);
    a.download = `squarefeet_leads_${dateStr}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(downloadUrl);
    showToast("Excel / CSV leads exported successfully!", "success");
  } catch (err) {
    showToast(`Export failed: ${err.message}`, "error");
  }
}

async function downloadSampleTemplate() {
  try {
    const baseUrl = getApiBaseUrl();
    const url = baseUrl ? `${baseUrl}/api/telecalling/template` : "/api/telecalling/template";
    const res = await fetch(url, {
      headers: {
        "Authorization": `Bearer ${state.token}`
      }
    });
    if (!res.ok) throw new Error("Could not download template");
    const blob = await res.blob();
    const downloadUrl = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = downloadUrl;
    a.download = "squarefeet_leads_import_template.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(downloadUrl);
  } catch (err) {
    showToast(`Template download failed: ${err.message}`, "error");
  }
}

function openImportModal() {
  importedCsvText = "";
  const fileInput = document.getElementById("leadImportFileInput");
  if (fileInput) fileInput.value = "";
  const statusEl = document.getElementById("importFileStatus");
  if (statusEl) statusEl.textContent = "No file chosen yet";
  const previewBox = document.getElementById("importPreviewBox");
  if (previewBox) previewBox.classList.add("hidden");
  const submitBtn = document.getElementById("btnSubmitImport");
  if (submitBtn) submitBtn.disabled = true;

  // Populate default agent select
  const agentSelect = document.getElementById("importDefaultAgentSelect");
  if (agentSelect) {
    agentSelect.innerHTML = '<option value="">⚡ Auto Assign Unspecified Leads to Least-Busy Agent</option>';
    state.agents.forEach(a => {
      const opt = document.createElement("option");
      opt.value = a.id;
      opt.textContent = `${a.full_name} (${a.username})`;
      agentSelect.appendChild(opt);
    });
  }

  openModal("importLeadsModal");
}

function handleImportFileSelect(e) {
  const file = e.target.files[0];
  if (!file) return;

  const statusEl = document.getElementById("importFileStatus");
  if (statusEl) {
    statusEl.textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
  }

  const reader = new FileReader();
  reader.onload = function(evt) {
    importedCsvText = evt.target.result;
    const lines = importedCsvText.split(/\r?\n/).filter(l => l.trim().length > 0);
    const rowCount = Math.max(0, lines.length - 1);
    const previewBox = document.getElementById("importPreviewBox");
    const previewCount = document.getElementById("importPreviewCount");
    const submitBtn = document.getElementById("btnSubmitImport");

    if (rowCount > 0) {
      if (previewCount) previewCount.textContent = `✓ ${rowCount} lead row(s) ready to import`;
      if (previewBox) previewBox.classList.remove("hidden");
      if (submitBtn) submitBtn.disabled = false;
    } else {
      if (previewCount) previewCount.textContent = "⚠ No data rows found in selected file.";
      if (previewBox) previewBox.classList.remove("hidden");
      if (submitBtn) submitBtn.disabled = true;
    }
  };
  reader.readAsText(file);
}

async function submitImportLeads() {
  if (!importedCsvText) {
    showToast("Please choose a CSV or Excel file first.", "warning");
    return;
  }

  const defaultAgentId = document.getElementById("importDefaultAgentSelect")?.value || "";
  const btn = document.getElementById("btnSubmitImport");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Importing...";
  }

  try {
    const res = await fetchApi("/api/telecalling/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        csv_content: importedCsvText,
        default_agent_id: defaultAgentId
      })
    });

    if (res.success) {
      let msg = `Successfully imported ${res.imported} leads!`;
      if (res.duplicates && res.duplicates > 0) {
        msg += ` (${res.duplicates} duplicates skipped to avoid duplicate entries)`;
      }
      showToast(msg, res.imported > 0 ? "success" : "warning");
      closeModal("importLeadsModal");
      await refreshAllData();
    } else {
      showToast(`Import failed: ${res.errors?.[0] || "Unknown error"}`, "error");
    }
  } catch (err) {
    showToast(`Import failed: ${err.message}`, "error");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Import Leads";
    }
  }
}
