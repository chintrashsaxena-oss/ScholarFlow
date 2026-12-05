/* ScholarFlow Frontend Controller (HTML + CSS + Vanilla JS + FastAPI REST API) */

const API_BASE = (window.SCHOLARFLOW_API_URL || "").replace(/\/$/, "");

const state = {
  token: localStorage.getItem("sf_token") || "",
  user: null,
  profile: null,
  schemes: [],
  applications: [],
  payments: [],
  grievances: [],
  notifications: [],
  overview: null,
  activeTab: "discover",
  schemeFilter: "All",
  schemeSearch: "",
  queueFilter: "all",
};

const STATUS_META = {
  submitted: { label: "Submitted", cls: "pill-info" },
  eligibility_flagged: { label: "Pre-Check Flagged", cls: "pill-warning" },
  institute_verified: { label: "Institute Verified", cls: "pill-info" },
  correction_requested: { label: "Correction Requested", cls: "pill-warning" },
  sanctioned: { label: "Sanctioned", cls: "pill-success" },
  disbursed: { label: "Disbursed", cls: "pill-success" },
  rejected: { label: "Rejected", cls: "pill-danger" },
};

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtMoney(val) {
  return "₹" + Number(val || 0).toLocaleString("en-IN");
}

function fmtDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toast(msg, isError = false) {
  const wrap = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = "toast" + (isError ? " error" : "");
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) {
    headers.set("Authorization", `Bearer ${state.token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res;
}

// ---------------------------------------------------------------------------
// Initialization & Auth
// ---------------------------------------------------------------------------
async function bootstrap() {
  bindStaticEvents();
  if (state.token) {
    try {
      state.user = await api("/api/auth/me");
    } catch (_) {
      state.token = "";
      localStorage.removeItem("sf_token");
      state.user = null;
    }
  }
  await refreshAllData();
  setDefaultTabForRole();
  renderAll();
}

function setDefaultTabForRole() {
  if (!state.user) {
    state.activeTab = "discover";
  } else if (state.user.role === "student") {
    state.activeTab = "discover";
  } else if (state.user.role === "institute_verifier") {
    state.activeTab = "verify_queue";
  } else if (state.user.role === "department_approver") {
    state.activeTab = "approval_queue";
  } else if (state.user.role === "admin") {
    state.activeTab = "analytics";
  }
}

async function refreshAllData() {
  const tasks = [
    api("/api/schemes?include_inactive=true").then((d) => (state.schemes = d)),
    api("/api/analytics/overview").then((d) => (state.overview = d)),
  ];
  if (state.user) {
    tasks.push(
      api("/api/applications").then((d) => (state.applications = d)),
      api("/api/payments").then((d) => (state.payments = d)),
      api("/api/grievances").then((d) => (state.grievances = d)),
      api("/api/notifications").then((d) => (state.notifications = d))
    );
    if (state.user.role === "student" || state.user.role === "admin") {
      tasks.push(api("/api/profile").then((d) => (state.profile = d)));
    }
  } else {
    state.applications = [];
    state.payments = [];
    state.grievances = [];
    state.notifications = [];
    state.profile = null;
  }
  await Promise.all(tasks);
}

function renderAll() {
  renderTopbar();
  renderOverviewStats();
  renderTabs();
  renderWorkspace();
}

function renderTopbar() {
  const roleChip = document.getElementById("userRoleChip");
  const nameLbl = document.getElementById("userNameLabel");
  const notifWrap = document.getElementById("notifWrap");
  const openAuthBtn = document.getElementById("openAuthBtn");
  const logoutBtn = document.getElementById("logoutBtn");

  if (state.user) {
    roleChip.textContent = state.user.role.replace("_", " ");
    roleChip.classList.remove("hidden");
    nameLbl.textContent = state.user.full_name;
    nameLbl.classList.remove("hidden");
    notifWrap.classList.remove("hidden");
    logoutBtn.classList.remove("hidden");
    openAuthBtn.textContent = "Switch Demo Role";
    renderNotifications();
  } else {
    roleChip.classList.add("hidden");
    nameLbl.classList.add("hidden");
    notifWrap.classList.add("hidden");
    logoutBtn.classList.add("hidden");
    openAuthBtn.textContent = "Sign In / Demo";
  }
}

function renderNotifications() {
  const unread = state.notifications.filter((n) => !n.is_read).length;
  const badge = document.getElementById("notifCount");
  badge.textContent = unread;
  badge.classList.toggle("hidden", unread === 0);

  const list = document.getElementById("notifList");
  if (!state.notifications.length) {
    list.innerHTML = '<p class="muted small-note">No notifications yet.</p>';
    return;
  }
  list.innerHTML = state.notifications
    .map(
      (n) => `
      <div class="notif-item ${n.is_read ? "" : "unread"}">
        <strong>${esc(n.title)}</strong>
        <div>${esc(n.message)}</div>
        <div class="muted small-note">${fmtDate(n.created_at)}</div>
      </div>`
    )
    .join("");
}

function renderOverviewStats() {
  if (!state.overview) return;
  document.getElementById("statSchemes").textContent = state.overview.active_schemes;
  document.getElementById("statApps").textContent = state.overview.total_applications;
  document.getElementById("statPending").textContent =
    state.overview.pending_institute + state.overview.pending_department;
  document.getElementById("statSanctioned").textContent = fmtMoney(
    state.overview.total_sanctioned_amount
  );
}

function getTabsForUser() {
  if (!state.user) {
    return [{ id: "discover", label: "Scheme Discovery" }];
  }
  if (state.user.role === "student") {
    return [
      { id: "discover", label: "Discover Schemes" },
      { id: "profile", label: "My Reusable Profile" },
      { id: "applications", label: `My Applications (${state.applications.length})` },
      { id: "payments", label: "Payments & Help Desk" },
    ];
  }
  if (state.user.role === "institute_verifier") {
    return [
      { id: "verify_queue", label: "Institute Verification Queue" },
      { id: "grievances", label: "Student Help Desk" },
      { id: "discover", label: "Scheme Catalogue" },
    ];
  }
  if (state.user.role === "department_approver") {
    return [
      { id: "approval_queue", label: "Department Approval Queue" },
      { id: "payments_admin", label: "Sanctions & Payments" },
      { id: "grievances", label: "Student Help Desk" },
    ];
  }
  return [
    { id: "analytics", label: "Analytics & Reports" },
    { id: "schemes_admin", label: "Scheme Configurator" },
    { id: "verify_queue", label: "Verification Queue" },
    { id: "approval_queue", label: "Approval Queue" },
    { id: "payments_admin", label: "Payments & UTR" },
    { id: "grievances", label: "Help Desk" },
  ];
}

function renderTabs() {
  const tabs = getTabsForUser();
  if (!tabs.some((t) => t.id === state.activeTab)) {
    state.activeTab = tabs[0].id;
  }
  const bar = document.getElementById("mainTabs");
  bar.innerHTML = tabs
    .map(
      (t) =>
        `<button class="tab-btn ${t.id === state.activeTab ? "active" : ""}" data-tab="${
          t.id
        }">${esc(t.label)}</button>`
    )
    .join("");
  bar.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      renderTabs();
      renderWorkspace();
    });
  });
}

function renderWorkspace() {
  const root = document.getElementById("workspaceRoot");
  switch (state.activeTab) {
    case "discover":
      root.innerHTML = renderDiscoverView();
      bindDiscoverEvents();
      break;
    case "profile":
      root.innerHTML = renderProfileView();
      bindProfileEvents();
      break;
    case "applications":
      root.innerHTML = renderStudentAppsView();
      bindStudentAppsEvents();
      break;
    case "payments":
      root.innerHTML = renderStudentPaymentsAndHelpView();
      bindGrievanceCreateEvents();
      break;
    case "verify_queue":
      root.innerHTML = renderOfficerQueueView("institute");
      bindOfficerQueueEvents();
      break;
    case "approval_queue":
      root.innerHTML = renderOfficerQueueView("department");
      bindOfficerQueueEvents();
      break;
    case "payments_admin":
      root.innerHTML = renderPaymentsAdminView();
      bindPaymentsAdminEvents();
      break;
    case "schemes_admin":
      root.innerHTML = renderSchemesAdminView();
      bindSchemesAdminEvents();
      break;
    case "grievances":
      root.innerHTML = renderGrievancesStaffView();
      bindGrievancesStaffEvents();
      break;
    case "analytics":
      root.innerHTML = renderAnalyticsView();
      bindExportEvents();
      break;
    default:
      root.innerHTML = renderDiscoverView();
  }
}

// ---------------------------------------------------------------------------
// View: Scheme Discovery
// ---------------------------------------------------------------------------
function renderDiscoverView() {
  const q = state.schemeSearch.toLowerCase();
  const filtered = state.schemes.filter((s) => {
    if (!s.is_active) return false;
    const typeOk = state.schemeFilter === "All" || s.provider_type === state.schemeFilter;
    const textOk =
      !q ||
      s.title.toLowerCase().includes(q) ||
      s.provider_name.toLowerCase().includes(q) ||
      s.category.toLowerCase().includes(q);
    return typeOk && textOk;
  });

  const cards = filtered
    .map((s) => {
      const match = s.eligibility_match;
      const matchBadge = match
        ? match.eligible
          ? '<span class="pill pill-success">Profile Matches Rules</span>'
          : '<span class="pill pill-warning">Pre-Check Flagged</span>'
        : `<span class="chip">${esc(s.provider_type)}</span>`;

      const actionBtn =
        !state.user
          ? `<button class="btn btn-primary btn-sm js-open-auth">Sign In to Apply</button>`
          : state.user.role === "student"
          ? `<button class="btn btn-primary btn-sm js-apply-scheme" data-id="${s.id}">Apply with Profile</button>`
          : `<span class="muted small-note">Student action</span>`;

      return `
      <article class="card scheme-card">
        <div>
          <div class="scheme-top">
            <span class="scheme-code">${esc(s.code)}</span>
            ${matchBadge}
          </div>
          <h3 class="scheme-title">${esc(s.title)}</h3>
          <p class="muted">${esc(s.provider_name)} &bull; ${esc(s.category)}</p>
          <p style="font-size:13.5px; margin:10px 0;">${esc(s.description)}</p>
          <div class="scheme-meta">
            <span class="chip">Max Income: ${fmtMoney(s.max_income)}</span>
            <span class="chip">Min Score: ${s.min_percentage}%</span>
            <span class="chip">Deadline: ${esc(s.deadline)}</span>
          </div>
          <div class="muted small-note">
            Docs: ${s.required_documents.map(esc).join(", ")}
          </div>
        </div>
        <div class="scheme-footer">
          <div>
            <div class="muted small-note">Award Amount</div>
            <div class="amount-highlight">${fmtMoney(s.award_amount)}</div>
          </div>
          ${actionBtn}
        </div>
      </article>`;
    })
    .join("");

  return `
    <div class="panel-header">
      <div>
        <h2>Scholarship Scheme Catalogue</h2>
        <p class="muted">Discover active institutional, CSR, and foundation programs.</p>
      </div>
      <div class="filter-row">
        <input type="text" id="schemeSearchInput" placeholder="Search scheme or provider..." value="${esc(
          state.schemeSearch
        )}" style="width:220px;" />
        <select id="schemeTypeFilter" class="filter-select">
          ${["All", "Institution", "CSR", "Foundation", "Government-Linked"]
            .map(
              (t) =>
                `<option value="${t}" ${state.schemeFilter === t ? "selected" : ""}>${t}</option>`
            )
            .join("")}
        </select>
      </div>
    </div>
    <div class="cards-grid">${cards || '<div class="card">No matching active schemes.</div>'}</div>
  `;
}

function bindDiscoverEvents() {
  document.getElementById("schemeSearchInput")?.addEventListener("input", (e) => {
    state.schemeSearch = e.target.value;
    renderWorkspace();
    document.getElementById("schemeSearchInput")?.focus();
  });
  document.getElementById("schemeTypeFilter")?.addEventListener("change", (e) => {
    state.schemeFilter = e.target.value;
    renderWorkspace();
  });
  document.querySelectorAll(".js-open-auth").forEach((b) =>
    b.addEventListener("click", () => openAuthModal())
  );
  document.querySelectorAll(".js-apply-scheme").forEach((b) =>
    b.addEventListener("click", () => openApplyModal(Number(b.dataset.id)))
  );
}

// ---------------------------------------------------------------------------
// View: Student Reusable Profile
// ---------------------------------------------------------------------------
function renderProfileView() {
  const p = state.profile || {};
  return `
    <div class="panel-header">
      <div>
        <h2>Reusable Student Profile ("Apply Once")</h2>
        <p class="muted">Maintain your verified identity, academic, income, and bank details once across all schemes.</p>
      </div>
    </div>
    <form id="profileForm" class="card">
      <div class="form-grid">
        <label>Roll / Enrollment Number
          <input type="text" name="roll_number" value="${esc(p.roll_number)}" required />
        </label>
        <label>Phone Number
          <input type="text" name="phone" value="${esc(p.phone)}" required />
        </label>
        <label>Institution
          <input type="text" name="institution" value="${esc(p.institution)}" required />
        </label>
        <label>Course / Program
          <input type="text" name="course" value="${esc(p.course)}" placeholder="e.g., B.Tech CSE" required />
        </label>
        <label>Semester / Year
          <input type="text" name="semester" value="${esc(p.semester)}" required />
        </label>
        <label>Social Category
          <select name="category">
            ${["General", "OBC", "SC", "ST", "EWS"]
              .map((c) => `<option value="${c}" ${p.category === c ? "selected" : ""}>${c}</option>`)
              .join("")}
          </select>
        </label>
        <label>Annual Family Income (₹)
          <input type="number" name="annual_income" value="${Number(p.annual_income || 0)}" min="0" required />
        </label>
        <label>Latest Academic Percentage (%)
          <input type="number" step="0.1" name="academic_percentage" value="${Number(
            p.academic_percentage || 0
          )}" min="0" max="100" required />
        </label>
        <label>Bank Account Last 4 Digits
          <input type="text" name="bank_account_last4" maxlength="4" value="${esc(p.bank_account_last4)}" required />
        </label>
        <label>Bank IFSC Code
          <input type="text" name="bank_ifsc" value="${esc(p.bank_ifsc)}" required />
        </label>
        <label>Student ID / Aadhaar Reference
          <input type="text" name="id_document_ref" value="${esc(p.id_document_ref)}" />
        </label>
      </div>
      <div style="margin-top:16px; display:flex; gap:10px;">
        <button type="submit" class="btn btn-primary">Save Reusable Profile</button>
      </div>
    </form>
  `;
}

function bindProfileEvents() {
  document.getElementById("profileForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      roll_number: fd.get("roll_number"),
      phone: fd.get("phone"),
      institution: fd.get("institution"),
      course: fd.get("course"),
      semester: fd.get("semester"),
      category: fd.get("category"),
      annual_income: Number(fd.get("annual_income")),
      academic_percentage: Number(fd.get("academic_percentage")),
      bank_account_last4: fd.get("bank_account_last4"),
      bank_ifsc: fd.get("bank_ifsc"),
      id_document_ref: fd.get("id_document_ref"),
    };
    try {
      state.profile = await api("/api/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.schemes = await api("/api/schemes?include_inactive=true");
      toast("Reusable profile saved and eligibility scores updated.");
      renderWorkspace();
    } catch (err) {
      toast(err.message, true);
    }
  });
}

// ---------------------------------------------------------------------------
// View: Student Applications & Live Status Timeline
// ---------------------------------------------------------------------------
function renderStatusPill(status) {
  const m = STATUS_META[status] || { label: status, cls: "pill-info" };
  return `<span class="pill ${m.cls}">${esc(m.label)}</span>`;
}

function renderStudentAppsView() {
  if (!state.applications.length) {
    return `
      <div class="card">
        <h3>No Applications Yet</h3>
        <p class="muted">Browse active scholarships under Discover Schemes and apply in one click.</p>
      </div>`;
  }

  const rows = state.applications
    .map(
      (a) => `
      <tr>
        <td class="mono">${esc(a.reference_no)}</td>
        <td>
          <strong>${esc(a.scheme_title)}</strong>
          <div class="muted small-note">${fmtMoney(a.award_amount)}</div>
        </td>
        <td>${renderStatusPill(a.status)}</td>
        <td>
          ${
            a.has_duplicate_flag
              ? '<span class="pill pill-danger">Duplicate Flag</span>'
              : a.has_eligibility_flag
              ? '<span class="pill pill-warning">Check Warnings</span>'
              : '<span class="pill pill-success">Pre-Checks Clear</span>'
          }
        </td>
        <td>${a.documents.length} uploaded</td>
        <td>${fmtDate(a.updated_at)}</td>
        <td>
          <button class="btn btn-outline btn-sm js-view-app" data-id="${a.id}">Timeline &amp; Docs</button>
        </td>
      </tr>`
    )
    .join("");

  return `
    <div class="panel-header">
      <div>
        <h2>My Applications &amp; Live Timeline</h2>
        <p class="muted">Track current holding office, upload documents, and view timestamped audit logs.</p>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Reference</th>
            <th>Scheme</th>
            <th>Current Stage</th>
            <th>Automated Pre-Check</th>
            <th>Documents</th>
            <th>Last Updated</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function bindStudentAppsEvents() {
  document.querySelectorAll(".js-view-app").forEach((b) =>
    b.addEventListener("click", () => openDetailModal(Number(b.dataset.id)))
  );
}

// ---------------------------------------------------------------------------
// View: Student Payments & Help Desk
// ---------------------------------------------------------------------------
function renderStudentPaymentsAndHelpView() {
  const payRows = state.payments
    .map(
      (p) => `
      <tr>
        <td class="mono">${esc(p.reference_no)}</td>
        <td>${esc(p.scheme_title)}</td>
        <td><strong>${fmtMoney(p.sanctioned_amount)}</strong></td>
        <td>${renderStatusPill(p.status)}</td>
        <td class="mono">${esc(p.batch_code || "Pending")}</td>
        <td class="mono">${esc(p.utr_number || "Pending")}</td>
      </tr>`
    )
    .join("");

  const grvRows = state.grievances
    .map(
      (g) => `
      <tr>
        <td class="mono">${esc(g.ticket_no)}</td>
        <td><strong>${esc(g.subject)}</strong><div class="muted small-note">${esc(g.description)}</div></td>
        <td>${esc(g.category)}</td>
        <td><span class="pill pill-info">${esc(g.status)}</span></td>
        <td>${esc(g.resolution_note || "Awaiting review")}</td>
      </tr>`
    )
    .join("");

  return `
    <div class="split-cols">
      <div>
        <div class="panel-header">
          <div>
            <h2>Sanction &amp; Payment Tracking</h2>
            <p class="muted">Track sanctioned amounts, batch IDs, and UTR reconciliation.</p>
          </div>
        </div>
        <div class="table-wrap" style="margin-bottom:20px;">
          <table>
            <thead>
              <tr><th>App Ref</th><th>Scheme</th><th>Amount</th><th>Status</th><th>Batch</th><th>UTR</th></tr>
            </thead>
            <tbody>${payRows || '<tr><td colspan="6" class="muted">No sanctioned payments yet.</td></tr>'}</tbody>
          </table>
        </div>

        <div class="panel-header">
          <div>
            <h2>My Grievance / Help Desk Tickets</h2>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Ticket</th><th>Issue</th><th>Category</th><th>Status</th><th>Response</th></tr>
            </thead>
            <tbody>${grvRows || '<tr><td colspan="5" class="muted">No tickets raised.</td></tr>'}</tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Raise a Support Ticket</h3>
        <form id="grievanceForm" class="form-stack">
          <label>Related Application (Optional)
            <select name="application_id">
              <option value="">General Query</option>
              ${state.applications
                .map((a) => `<option value="${a.id}">${esc(a.reference_no)} — ${esc(a.scheme_title)}</option>`)
                .join("")}
            </select>
          </label>
          <label>Category
            <select name="category">
              <option>Status Delay</option>
              <option>Document Query</option>
              <option>Eligibility Clarification</option>
              <option>Payment / UTR Issue</option>
            </select>
          </label>
          <label>Subject
            <input type="text" name="subject" required placeholder="Short summary of your issue" />
          </label>
          <label>Description
            <textarea name="description" rows="4" required placeholder="Provide details so officers can resolve quickly..."></textarea>
          </label>
          <button type="submit" class="btn btn-primary">Submit Ticket</button>
        </form>
      </div>
    </div>
  `;
}

function bindGrievanceCreateEvents() {
  document.getElementById("grievanceForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const appIdRaw = fd.get("application_id");
    try {
      await api("/api/grievances", {
        method: "POST",
        body: JSON.stringify({
          application_id: appIdRaw ? Number(appIdRaw) : null,
          category: fd.get("category"),
          subject: fd.get("subject"),
          description: fd.get("description"),
        }),
      });
      state.grievances = await api("/api/grievances");
      toast("Help desk ticket created.");
      renderWorkspace();
    } catch (err) {
      toast(err.message, true);
    }
  });
}

// ---------------------------------------------------------------------------
// View: Institute Verifier & Department Approver Queues
// ---------------------------------------------------------------------------
function renderOfficerQueueView(stage) {
  const defaultPending = stage === "institute" ? ["submitted", "eligibility_flagged"] : ["institute_verified"];
  const list = state.applications.filter((a) => {
    if (state.queueFilter === "pending") return defaultPending.includes(a.status);
    if (state.queueFilter === "flagged") return a.has_eligibility_flag || a.has_duplicate_flag;
    return true;
  });

  const rows = list
    .map(
      (a) => `
      <tr>
        <td class="mono">${esc(a.reference_no)}</td>
        <td>
          <strong>${esc(a.student_name)}</strong>
          <div class="muted small-note">Roll: ${esc(a.submitted_snapshot?.roll_number || "—")}</div>
        </td>
        <td>
          <strong>${esc(a.scheme_title)}</strong>
          <div class="muted small-note">${fmtMoney(a.award_amount)}</div>
        </td>
        <td>${renderStatusPill(a.status)}</td>
        <td>
          ${
            a.has_duplicate_flag
              ? '<span class="pill pill-danger">Duplicate</span> '
              : ""
          }
          ${
            a.has_eligibility_flag
              ? '<span class="pill pill-warning">Flagged</span>'
              : '<span class="pill pill-success">Clear</span>'
          }
        </td>
        <td>${a.documents.length} file(s)</td>
        <td>
          <button class="btn btn-primary btn-sm js-view-app" data-id="${a.id}">Review &amp; Act</button>
        </td>
      </tr>`
    )
    .join("");

  return `
    <div class="panel-header">
      <div>
        <h2>${stage === "institute" ? "Institute Verification Queue" : "Department Approval Queue"}</h2>
        <p class="muted">Inspect checklists, automated flags, uploaded documents, and record accountable decisions.</p>
      </div>
      <div class="filter-row">
        <select id="queueFilterSelect" class="filter-select">
          <option value="all" ${state.queueFilter === "all" ? "selected" : ""}>All Applications</option>
          <option value="pending" ${state.queueFilter === "pending" ? "selected" : ""}>Pending This Stage</option>
          <option value="flagged" ${state.queueFilter === "flagged" ? "selected" : ""}>Flagged Pre-Checks</option>
        </select>
        <button class="btn btn-outline btn-sm" id="exportCsvBtn">Export CSV Report</button>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Ref No</th><th>Applicant</th><th>Scheme</th><th>Status</th><th>Pre-Check</th><th>Docs</th><th>Action</th></tr>
        </thead>
        <tbody>${rows || '<tr><td colspan="7" class="muted">No applications in this view.</td></tr>'}</tbody>
      </table>
    </div>
  `;
}

function bindOfficerQueueEvents() {
  document.getElementById("queueFilterSelect")?.addEventListener("change", (e) => {
    state.queueFilter = e.target.value;
    renderWorkspace();
  });
  document.getElementById("exportCsvBtn")?.addEventListener("click", downloadCsvReport);
  document.querySelectorAll(".js-view-app").forEach((b) =>
    b.addEventListener("click", () => openDetailModal(Number(b.dataset.id)))
  );
}

// ---------------------------------------------------------------------------
// View: Payments & UTR Reconciliation (Approver / Admin)
// ---------------------------------------------------------------------------
function renderPaymentsAdminView() {
  const rows = state.payments
    .map(
      (p) => `
      <tr>
        <td class="mono">${esc(p.reference_no)}</td>
        <td>${esc(p.student_name)}</td>
        <td>${esc(p.scheme_title)}</td>
        <td><strong>${fmtMoney(p.sanctioned_amount)}</strong></td>
        <td>${renderStatusPill(p.status)}</td>
        <td><input type="text" class="input js-pay-batch" data-id="${p.id}" value="${esc(
        p.batch_code
      )}" placeholder="BATCH-2026-02" style="width:140px;" /></td>
        <td><input type="text" class="input js-pay-utr" data-id="${p.id}" value="${esc(
        p.utr_number
      )}" placeholder="UTR Reference" style="width:160px;" /></td>
        <td>
          <select class="js-pay-status" data-id="${p.id}" style="width:140px;">
            ${["sanctioned", "batch_queued", "disbursed", "failed"]
              .map((st) => `<option value="${st}" ${p.status === st ? "selected" : ""}>${st}</option>`)
              .join("")}
          </select>
        </td>
        <td><button class="btn btn-primary btn-sm js-save-pay" data-id="${p.id}">Update</button></td>
      </tr>`
    )
    .join("");

  return `
    <div class="panel-header">
      <div>
        <h2>Payment Batch &amp; UTR Reconciliation</h2>
        <p class="muted">Update payment batches, record UTR numbers, and notify students automatically.</p>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>App Ref</th><th>Student</th><th>Scheme</th><th>Amount</th><th>Status</th><th>Batch Code</th><th>UTR Number</th><th>Set Status</th><th>Save</th></tr>
        </thead>
        <tbody>${rows || '<tr><td colspan="9" class="muted">No sanctioned payments yet.</td></tr>'}</tbody>
      </table>
    </div>
  `;
}

function bindPaymentsAdminEvents() {
  document.querySelectorAll(".js-save-pay").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      const batch = document.querySelector(`.js-pay-batch[data-id="${id}"]`).value;
      const utr = document.querySelector(`.js-pay-utr[data-id="${id}"]`).value;
      const status = document.querySelector(`.js-pay-status[data-id="${id}"]`).value;
      try {
        await api(`/api/payments/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status, batch_code: batch, utr_number: utr, remarks: "" }),
        });
        await refreshAllData();
        toast("Payment record updated.");
        renderAll();
      } catch (err) {
        toast(err.message, true);
      }
    })
  );
}

// ---------------------------------------------------------------------------
// View: Admin Scheme Configurator
// ---------------------------------------------------------------------------
function renderSchemesAdminView() {
  const rows = state.schemes
    .map(
      (s) => `
      <tr>
        <td class="mono">${esc(s.code)}<div class="muted small-note">v${s.version}</div></td>
        <td><strong>${esc(s.title)}</strong><div class="muted small-note">${esc(s.provider_name)}</div></td>
        <td>${fmtMoney(s.award_amount)}</td>
        <td>Income &le; ${fmtMoney(s.max_income)}<br/>Score &ge; ${s.min_percentage}%</td>
        <td>${s.is_active ? '<span class="pill pill-success">Active</span>' : '<span class="pill pill-danger">Paused</span>'}</td>
        <td>
          <button class="btn btn-ghost btn-sm js-toggle-scheme" data-id="${s.id}" data-active="${
        s.is_active
      }">${s.is_active ? "Pause" : "Activate"}</button>
        </td>
      </tr>`
    )
    .join("");

  return `
    <div class="split-cols">
      <div>
        <div class="panel-header">
          <div>
            <h2>Configured Schemes (Versioned Rules)</h2>
            <p class="muted">Adapt eligibility thresholds and required documents without redeploying code.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Code</th><th>Scheme</th><th>Award</th><th>Rules</th><th>State</th><th>Toggle</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Create New Scheme</h3>
        <form id="createSchemeForm" class="form-stack">
          <label>Scheme Code
            <input type="text" name="code" required placeholder="e.g., SF-HOSTEL-2026" />
          </label>
          <label>Title
            <input type="text" name="title" required placeholder="Hostel Support Scholarship" />
          </label>
          <label>Provider Name
            <input type="text" name="provider_name" required value="SR Group of Institutions" />
          </label>
          <label>Provider Type
            <select name="provider_type">
              <option>Institution</option>
              <option>CSR</option>
              <option>Foundation</option>
              <option>Government-Linked</option>
            </select>
          </label>
          <label>Category
            <input type="text" name="category" required value="Need-Based" />
          </label>
          <label>Description
            <textarea name="description" rows="2" required></textarea>
          </label>
          <div class="form-grid">
            <label>Award Amount (₹)
              <input type="number" name="award_amount" required min="1000" value="30000" />
            </label>
            <label>Max Income (₹)
              <input type="number" name="max_income" required min="0" value="500000" />
            </label>
            <label>Min Score (%)
              <input type="number" name="min_percentage" required min="0" max="100" value="65" />
            </label>
            <label>Deadline
              <input type="date" name="deadline" required value="2027-01-31" />
            </label>
          </div>
          <label>Required Documents (comma-separated)
            <input type="text" name="required_documents" value="Income Certificate, Academic Marksheet, Institute ID Card, Bank Passbook" />
          </label>
          <button type="submit" class="btn btn-primary">Publish Scheme</button>
        </form>
      </div>
    </div>
  `;
}

function bindSchemesAdminEvents() {
  document.querySelectorAll(".js-toggle-scheme").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      const isActive = btn.dataset.active === "true";
      try {
        await api(`/api/schemes/${id}`, {
          method: "PUT",
          body: JSON.stringify({ is_active: !isActive }),
        });
        await refreshAllData();
        toast("Scheme status updated.");
        renderAll();
      } catch (err) {
        toast(err.message, true);
      }
    })
  );

  document.getElementById("createSchemeForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const docs = String(fd.get("required_documents") || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      await api("/api/schemes", {
        method: "POST",
        body: JSON.stringify({
          code: fd.get("code"),
          title: fd.get("title"),
          provider_name: fd.get("provider_name"),
          provider_type: fd.get("provider_type"),
          category: fd.get("category"),
          description: fd.get("description"),
          award_amount: Number(fd.get("award_amount")),
          max_income: Number(fd.get("max_income")),
          min_percentage: Number(fd.get("min_percentage")),
          eligible_categories: ["All"],
          required_documents: docs,
          deadline: fd.get("deadline"),
        }),
      });
      await refreshAllData();
      toast("New scholarship scheme published.");
      renderAll();
    } catch (err) {
      toast(err.message, true);
    }
  });
}

// ---------------------------------------------------------------------------
// View: Grievances (Staff)
// ---------------------------------------------------------------------------
function renderGrievancesStaffView() {
  const rows = state.grievances
    .map(
      (g) => `
      <tr>
        <td class="mono">${esc(g.ticket_no)}</td>
        <td>${esc(g.student_name)}</td>
        <td><strong>${esc(g.subject)}</strong><div class="muted small-note">${esc(g.description)}</div></td>
        <td>
          <select class="js-grv-status" data-id="${g.id}" style="width:130px;">
            ${["open", "in_review", "resolved"]
              .map((st) => `<option value="${st}" ${g.status === st ? "selected" : ""}>${st}</option>`)
              .join("")}
          </select>
        </td>
        <td>
          <input type="text" class="input js-grv-note" data-id="${g.id}" value="${esc(
        g.resolution_note
      )}" placeholder="Enter response..." />
        </td>
        <td><button class="btn btn-primary btn-sm js-save-grv" data-id="${g.id}">Save</button></td>
      </tr>`
    )
    .join("");

  return `
    <div class="panel-header">
      <div>
        <h2>Grievance &amp; Help Desk Resolution</h2>
        <p class="muted">Respond to student queries and record resolution notes.</p>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Ticket</th><th>Student</th><th>Issue</th><th>Status</th><th>Resolution Note</th><th>Action</th></tr></thead>
        <tbody>${rows || '<tr><td colspan="6" class="muted">No grievance tickets found.</td></tr>'}</tbody>
      </table>
    </div>
  `;
}

function bindGrievancesStaffEvents() {
  document.querySelectorAll(".js-save-grv").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      const status = document.querySelector(`.js-grv-status[data-id="${id}"]`).value;
      const resolution_note = document.querySelector(`.js-grv-note[data-id="${id}"]`).value;
      try {
        await api(`/api/grievances/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status, resolution_note }),
        });
        await refreshAllData();
        toast("Grievance ticket updated.");
        renderAll();
      } catch (err) {
        toast(err.message, true);
      }
    })
  );
}

// ---------------------------------------------------------------------------
// View: Admin Analytics & Operational Reporting
// ---------------------------------------------------------------------------
function renderAnalyticsView() {
  const o = state.overview || { by_status: {}, by_scheme: {} };
  const total = Math.max(o.total_applications || 1, 1);

  const statusBars = Object.entries(o.by_status || {})
    .map(([k, v]) => {
      const pct = Math.round((v / total) * 100);
      return `
        <div class="bar-row">
          <div class="bar-label"><span>${esc(k.replace("_", " "))}</span><span>${v} (${pct}%)</span></div>
          <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
        </div>`;
    })
    .join("");

  const schemeBars = Object.entries(o.by_scheme || {})
    .map(([k, v]) => {
      const pct = Math.round((v / total) * 100);
      return `
        <div class="bar-row">
          <div class="bar-label"><span>${esc(k)}</span><span>${v}</span></div>
          <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
        </div>`;
    })
    .join("");

  return `
    <div class="panel-header">
      <div>
        <h2>Operational Analytics &amp; Audit Reporting</h2>
        <p class="muted">Live throughput across verification, approval, disbursement, and open tickets.</p>
      </div>
      <button class="btn btn-primary btn-sm" id="exportCsvBtn">Download Operational CSV</button>
    </div>
    <div class="split-cols">
      <div class="card">
        <h3 style="margin-top:0;">Applications by Workflow Stage</h3>
        ${statusBars || '<p class="muted">No applications recorded.</p>'}
      </div>
      <div class="card">
        <h3 style="margin-top:0;">Scheme Utilization</h3>
        ${schemeBars || '<p class="muted">No scheme activity yet.</p>'}
        <hr style="border:none; border-top:1px solid var(--border); margin:16px 0;" />
        <div class="muted">Total Disbursed: <strong>${fmtMoney(o.total_disbursed_amount)}</strong></div>
        <div class="muted">Open Grievance Tickets: <strong>${o.open_grievances || 0}</strong></div>
      </div>
    </div>
  `;
}

function bindExportEvents() {
  document.getElementById("exportCsvBtn")?.addEventListener("click", downloadCsvReport);
}

async function downloadCsvReport() {
  try {
    const res = await fetch(`${API_BASE}/api/reports/applications.csv`, {
      headers: { Authorization: `Bearer ${state.token}` },
    });
    if (!res.ok) throw new Error("Failed to export CSV");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "scholarflow_applications_report.csv";
    a.click();
    URL.revokeObjectURL(url);
    toast("Operational CSV downloaded.");
  } catch (err) {
    toast(err.message, true);
  }
}

// ---------------------------------------------------------------------------
// Modals: Auth, Apply, and Detailed Application Timeline + Officer Actions
// ---------------------------------------------------------------------------
function openAuthModal() {
  document.getElementById("authError").classList.add("hidden");
  document.getElementById("authModal").classList.remove("hidden");
}

function closeAuthModal() {
  document.getElementById("authModal").classList.add("hidden");
}

async function performLogin(email, password) {
  const data = await api("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  state.token = data.access_token;
  state.user = data.user;
  localStorage.setItem("sf_token", state.token);
  await refreshAllData();
  setDefaultTabForRole();
  closeAuthModal();
  renderAll();
  toast(`Signed in as ${data.user.full_name} (${data.user.role.replace("_", " ")})`);
}

function openApplyModal(schemeId) {
  const scheme = state.schemes.find((s) => s.id === schemeId);
  if (!scheme) return;
  document.getElementById("applySchemeId").value = scheme.id;
  document.getElementById("applyModalTitle").textContent = scheme.title;
  document.getElementById("applyModalSubtitle").textContent = `${scheme.provider_name} • Award: ${fmtMoney(
    scheme.award_amount
  )}`;

  const match = scheme.eligibility_match;
  const box = document.getElementById("applyPrecheckPreview");
  if (match) {
    box.innerHTML =
      `<strong>Automated Rule-Based Pre-Check (Non-Blocking)</strong>` +
      match.checks
        .map(
          (c) => `
          <div class="precheck-item">
            <span>${esc(c.rule)}: ${esc(c.detail)}</span>
            <strong style="color:${c.passed ? "var(--success)" : "var(--warning)"}">${
            c.passed ? "PASS" : "FLAG"
          }</strong>
          </div>`
        )
        .join("");
  } else {
    box.innerHTML = `<p class="muted">Complete your Student Profile for live eligibility checks.</p>`;
  }

  document.getElementById("applyModal").classList.remove("hidden");
}

async function openDetailModal(appId) {
  try {
    const app = await api(`/api/applications/${appId}`);
    document.getElementById("detailTitle").textContent = `${app.reference_no} — ${app.scheme_title}`;
    document.getElementById("detailSub").textContent = `Applicant: ${app.student_name} (${app.student_email})`;

    const stageOrder = ["Submitted", "Pre-Check", "Institute Verify", "Dept Approval", "Sanction & Pay"];
    const stepClasses = computeTimelineClasses(app);

    const timelineHtml = `
      <div class="timeline-steps">
        ${stageOrder
          .map((lbl, idx) => `<div class="t-step ${stepClasses[idx]}">${lbl}</div>`)
          .join("")}
      </div>`;

    const checksHtml = (app.precheck_results?.checks || [])
      .map(
        (c) => `
        <div class="precheck-item">
          <span>${esc(c.rule)} — ${esc(c.detail)}</span>
          <strong style="color:${c.passed ? "var(--success)" : "var(--warning)"}">${
          c.passed ? "PASS" : "FLAG"
        }</strong>
        </div>`
      )
      .join("");

    const snap = app.submitted_snapshot || {};
    const docsHtml = app.documents.length
      ? app.documents
          .map(
            (d) => `
            <div class="precheck-item">
              <span><strong>${esc(d.doc_type)}</strong> (${esc(d.original_filename)})</span>
              <span>
                <span class="chip">${esc(d.verified_status)}</span>
                <button class="btn-link js-dl-doc" data-doc-id="${d.id}" data-name="${esc(
              d.original_filename
            )}">Download</button>
              </span>
            </div>`
          )
          .join("")
      : '<p class="muted small-note">No documents uploaded yet.</p>';

    const uploadHtml =
      state.user?.role === "student"
        ? `
        <form id="docUploadForm" class="form-grid" style="margin-top:12px; align-items:end;">
          <label>Document Type
            <select name="doc_type">
              ${(app.required_documents || ["Income Certificate", "Academic Marksheet", "Institute ID Card", "Bank Passbook"])
                .map((d) => `<option value="${esc(d)}">${esc(d)}</option>`)
                .join("")}
              <option value="Other Supporting Document">Other Supporting Document</option>
            </select>
          </label>
          <label>Select File (PDF/Image, max 5 MB)
            <input type="file" name="file" required />
          </label>
          <button type="submit" class="btn btn-outline btn-sm">Upload Document</button>
        </form>
        ${
          app.status === "correction_requested"
            ? `<div style="margin-top:12px;"><button class="btn btn-warning btn-sm" id="resubmitAppBtn">Resubmit After Corrections</button></div>`
            : ""
        }`
        : "";

    const officerHtml = renderOfficerActionPanel(app);

    const auditHtml = app.audit_logs
      .map(
        (log) => `
        <tr>
          <td>${fmtDate(log.created_at)}</td>
          <td><strong>${esc(log.actor_name)}</strong><div class="muted small-note">${esc(
          log.actor_role
        )}</div></td>
          <td>${esc(log.action)}</td>
          <td>${esc(log.to_status || "—")}</td>
          <td>${esc(log.note)}</td>
        </tr>`
      )
      .join("");

    document.getElementById("detailBody").innerHTML = `
      <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
        ${renderStatusPill(app.status)}
        <span class="chip">Award: ${fmtMoney(app.award_amount)}</span>
        ${app.has_duplicate_flag ? '<span class="pill pill-danger">Duplicate Flagged</span>' : ""}
      </div>
      ${timelineHtml}

      <div class="split-cols" style="margin-bottom:14px;">
        <div class="card" style="padding:14px;">
          <h4 style="margin:0 0 8px;">Profile Snapshot</h4>
          <div class="muted small-note">Roll: <strong class="mono">${esc(snap.roll_number || "—")}</strong></div>
          <div class="muted small-note">Course: ${esc(snap.course || "—")} (Sem ${esc(snap.semester || "—")})</div>
          <div class="muted small-note">Category: ${esc(snap.category || "—")} | Income: ${fmtMoney(
      snap.annual_income
    )} | Score: ${snap.academic_percentage || 0}%</div>
          <div class="muted small-note">Bank: ****${esc(snap.bank_account_last4 || "—")} (${esc(
      snap.bank_ifsc || "—"
    )})</div>
          <p style="margin:8px 0 0; font-size:13px;"><strong>SOP:</strong> ${esc(
            app.statement_of_purpose || "—"
          )}</p>
        </div>

        <div class="precheck-box" style="margin-bottom:0;">
          <strong>Automated Pre-Checks</strong>
          ${checksHtml || '<p class="muted small-note">No check data.</p>'}
        </div>
      </div>

      <div class="card" style="padding:14px; margin-bottom:14px;">
        <h4 style="margin:0 0 8px;">Supporting Documents</h4>
        ${docsHtml}
        ${uploadHtml}
      </div>

      ${officerHtml}

      <h4 style="margin:14px 0 8px;">Immutable Audit Trail</h4>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Timestamp</th><th>Actor</th><th>Action</th><th>New Status</th><th>Note</th></tr></thead>
          <tbody>${auditHtml}</tbody>
        </table>
      </div>
    `;

    bindDetailModalEvents(app);
    document.getElementById("detailModal").classList.remove("hidden");
  } catch (err) {
    toast(err.message, true);
  }
}

function computeTimelineClasses(app) {
  const s = app.status;
  if (s === "rejected") return ["done", "done", "done", "bad", ""];
  if (s === "correction_requested") return ["done", "warn", "warn", "", ""];
  if (s === "submitted" || s === "eligibility_flagged")
    return ["done", app.has_eligibility_flag ? "warn" : "done", "active", "", ""];
  if (s === "institute_verified") return ["done", "done", "done", "active", ""];
  if (s === "sanctioned") return ["done", "done", "done", "done", "active"];
  if (s === "disbursed") return ["done", "done", "done", "done", "done"];
  return ["active", "", "", "", ""];
}

function renderOfficerActionPanel(app) {
  if (!state.user || state.user.role === "student") return "";

  const canVerify =
    (state.user.role === "institute_verifier" || state.user.role === "admin") &&
    ["submitted", "eligibility_flagged", "correction_requested"].includes(app.status);

  const canApprove =
    (state.user.role === "department_approver" || state.user.role === "admin") &&
    ["institute_verified", "submitted", "eligibility_flagged"].includes(app.status);

  if (!canVerify && !canApprove) return "";

  return `
    <div class="card" style="padding:14px; margin-bottom:14px; border-color:var(--accent);">
      <h4 style="margin:0 0 8px;">Officer Decision Panel</h4>
      <label style="margin-bottom:10px;">Remarks / Clarification / Rejection Reason
        <textarea id="officerRemarks" rows="2" placeholder="Record verification note, correction checklist, or decision reason..."></textarea>
      </label>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        ${
          canVerify
            ? `
            <button class="btn btn-success btn-sm js-verify-act" data-act="verify">Verify &amp; Forward</button>
            <button class="btn btn-warning btn-sm js-verify-act" data-act="request_correction">Return for Correction</button>
            <button class="btn btn-ghost btn-sm js-verify-act" data-act="flag">Flag for Review</button>
          `
            : ""
        }
        ${
          canApprove
            ? `
            <button class="btn btn-success btn-sm js-decide-act" data-act="approve_sanction">Approve &amp; Sanction</button>
            <button class="btn btn-warning btn-sm js-decide-act" data-act="request_correction">Return for Correction</button>
            <button class="btn btn-danger btn-sm js-decide-act" data-act="reject">Reject Application</button>
          `
            : ""
        }
      </div>
    </div>
  `;
}

function bindDetailModalEvents(app) {
  document.querySelectorAll(".js-dl-doc").forEach((btn) =>
    btn.addEventListener("click", async () => {
      try {
        const res = await fetch(`${API_BASE}/api/documents/${btn.dataset.docId}/download`, {
          headers: { Authorization: `Bearer ${state.token}` },
        });
        if (!res.ok) throw new Error("Download failed");
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = btn.dataset.name;
        a.click();
        URL.revokeObjectURL(url);
      } catch (err) {
        toast(err.message, true);
      }
    })
  );

  document.getElementById("docUploadForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api(`/api/applications/${app.id}/documents`, {
        method: "POST",
        body: fd,
      });
      await refreshAllData();
      toast("Document uploaded & pre-checks refreshed.");
      openDetailModal(app.id);
      renderAll();
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.getElementById("resubmitAppBtn")?.addEventListener("click", async () => {
    try {
      await api(`/api/applications/${app.id}/resubmit`, {
        method: "POST",
        body: JSON.stringify({ statement_of_purpose: "" }),
      });
      await refreshAllData();
      toast("Application resubmitted for verification.");
      openDetailModal(app.id);
      renderAll();
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.querySelectorAll(".js-verify-act").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const remarks = document.getElementById("officerRemarks").value;
      try {
        await api(`/api/workflow/${app.id}/verify`, {
          method: "POST",
          body: JSON.stringify({ action: btn.dataset.act, remarks }),
        });
        await refreshAllData();
        toast("Verification decision recorded.");
        openDetailModal(app.id);
        renderAll();
      } catch (err) {
        toast(err.message, true);
      }
    })
  );

  document.querySelectorAll(".js-decide-act").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const remarks = document.getElementById("officerRemarks").value;
      const action = btn.dataset.act;
      if (action === "reject" && !remarks.trim()) {
        toast("Please enter a rejection reason in the remarks field.", true);
        return;
      }
      try {
        await api(`/api/workflow/${app.id}/decide`, {
          method: "POST",
          body: JSON.stringify({
            action,
            remarks,
            rejection_reason: action === "reject" ? remarks : "",
          }),
        });
        await refreshAllData();
        toast("Department decision recorded.");
        openDetailModal(app.id);
        renderAll();
      } catch (err) {
        toast(err.message, true);
      }
    })
  );
}

// ---------------------------------------------------------------------------
// Global Static Bindings
// ---------------------------------------------------------------------------
function bindStaticEvents() {
  document.getElementById("brandHomeBtn").addEventListener("click", () => {
    state.activeTab = "discover";
    renderTabs();
    renderWorkspace();
  });

  document.getElementById("openAuthBtn").addEventListener("click", openAuthModal);
  document.getElementById("closeAuthBtn").addEventListener("click", closeAuthModal);

  document.getElementById("logoutBtn").addEventListener("click", async () => {
    state.token = "";
    state.user = null;
    localStorage.removeItem("sf_token");
    await refreshAllData();
    setDefaultTabForRole();
    renderAll();
    toast("Signed out.");
  });

  document.getElementById("showLoginTab").addEventListener("click", () => {
    document.getElementById("showLoginTab").classList.add("active");
    document.getElementById("showRegisterTab").classList.remove("active");
    document.getElementById("loginForm").classList.remove("hidden");
    document.getElementById("registerForm").classList.add("hidden");
  });

  document.getElementById("showRegisterTab").addEventListener("click", () => {
    document.getElementById("showRegisterTab").classList.add("active");
    document.getElementById("showLoginTab").classList.remove("active");
    document.getElementById("registerForm").classList.remove("hidden");
    document.getElementById("loginForm").classList.add("hidden");
  });

  document.querySelectorAll(".demo-btn").forEach((btn) =>
    btn.addEventListener("click", async () => {
      try {
        await performLogin(btn.dataset.demoEmail, "demo1234");
      } catch (err) {
        const errBox = document.getElementById("authError");
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    })
  );

  document.getElementById("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await performLogin(
        document.getElementById("loginEmail").value,
        document.getElementById("loginPassword").value
      );
    } catch (err) {
      const errBox = document.getElementById("authError");
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("registerForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("regName").value,
          email: document.getElementById("regEmail").value,
          institution: document.getElementById("regInstitution").value,
          department: document.getElementById("regDepartment").value,
          password: document.getElementById("regPassword").value,
        }),
      });
      state.token = data.access_token;
      state.user = data.user;
      localStorage.setItem("sf_token", state.token);
      await refreshAllData();
      state.activeTab = "profile";
      closeAuthModal();
      renderAll();
      toast("Account created! Complete your reusable Student Profile.");
    } catch (err) {
      const errBox = document.getElementById("authError");
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("closeApplyBtn").addEventListener("click", () => {
    document.getElementById("applyModal").classList.add("hidden");
  });

  document.getElementById("applyForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const created = await api("/api/applications", {
        method: "POST",
        body: JSON.stringify({
          scheme_id: Number(document.getElementById("applySchemeId").value),
          statement_of_purpose: document.getElementById("applySop").value,
        }),
      });
      document.getElementById("applyModal").classList.add("hidden");
      document.getElementById("applySop").value = "";
      await refreshAllData();
      state.activeTab = "applications";
      renderAll();
      toast(`Submitted ${created.reference_no}! Upload supporting documents now.`);
      openDetailModal(created.id);
    } catch (err) {
      toast(err.message, true);
    }
  });

  document.getElementById("closeDetailBtn").addEventListener("click", () => {
    document.getElementById("detailModal").classList.add("hidden");
  });

  document.getElementById("notifToggleBtn").addEventListener("click", () => {
    document.getElementById("notifDropdown").classList.toggle("hidden");
  });

  document.getElementById("markReadBtn").addEventListener("click", async () => {
    await api("/api/notifications/read-all", { method: "POST" });
    state.notifications = state.notifications.map((n) => ({ ...n, is_read: true }));
    renderNotifications();
  });
}

bootstrap();
