/* Administrator Portal Logic */
window.AdminApp = (function () {
  const {
    escapeHtml,
    formatDate,
    formatDateTime,
    formatBytes,
    statusBadgeClass,
    renderBadge,
    showAlert,
    clearAlert,
    setLoadingHtml,
    humanStatus,
    renderEvidenceRiskBlock,
    renderWeatherSummary,
    showBlobModal,
    confirmDialog,
  } = window.Utils;

  // Exact allowed transitions matching backend/workflows.py
  const VERIFICATION_TRANSITIONS = {
    PENDING: ["UNDER_REVIEW", "AI_REVIEWED", "MORE_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
    AI_REVIEWED: ["UNDER_REVIEW", "MORE_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
    MORE_INFORMATION_REQUIRED: ["UNDER_REVIEW", "APPROVED", "REJECTED"],
    UNDER_REVIEW: ["MORE_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
    APPROVED: ["UNDER_REVIEW", "MORE_INFORMATION_REQUIRED", "REJECTED", "SUSPENDED"],
    SUSPENDED: ["UNDER_REVIEW", "MORE_INFORMATION_REQUIRED", "APPROVED", "REJECTED"],
    REJECTED: ["UNDER_REVIEW"],
  };

  function renderSpecialistSummaryCards(byStatus) {
    const counts = byStatus || {};
    const total = Object.values(counts).reduce((a, b) => a + Number(b || 0), 0);
    return `
      <div class="stat-card"><div class="stat-label">Total Specialists</div><div class="stat-value">${total}</div><div class="stat-sub">All registered accounts</div></div>
      <div class="stat-card"><div class="stat-label">Pending Verification</div><div class="stat-value">${counts.PENDING || 0}</div><div class="stat-sub">Awaiting admin review</div></div>
      <div class="stat-card"><div class="stat-label">Under Review</div><div class="stat-value">${counts.UNDER_REVIEW || 0}</div><div class="stat-sub">More info: ${counts.MORE_INFORMATION_REQUIRED || 0}</div></div>
      <div class="stat-card"><div class="stat-label">Approved Specialists</div><div class="stat-value">${counts.APPROVED || 0}</div><div class="stat-sub">Authorized for cases</div></div>
      <div class="stat-card"><div class="stat-label">Rejected Applications</div><div class="stat-value">${counts.REJECTED || 0}</div><div class="stat-sub">Not authorized</div></div>
      <div class="stat-card"><div class="stat-label">Suspended Specialists</div><div class="stat-value">${counts.SUSPENDED || 0}</div><div class="stat-sub">Access paused</div></div>
    `;
  }

  const ADMIN_CASE_TRANSITIONS = {
    OPEN: ["CANCELLED", "CLOSED"],
    ACCEPTED: ["UNDER_REVIEW", "WAITING_FOR_FARMER", "RESPONDED", "RESOLVED", "CLOSED", "CANCELLED"],
    UNDER_REVIEW: ["WAITING_FOR_FARMER", "RESPONDED", "RESOLVED", "CLOSED", "CANCELLED"],
    WAITING_FOR_FARMER: ["UNDER_REVIEW", "RESPONDED", "RESOLVED", "CLOSED", "CANCELLED"],
    RESPONDED: ["UNDER_REVIEW", "WAITING_FOR_FARMER", "RESOLVED", "CLOSED", "CANCELLED"],
    RESOLVED: ["CLOSED", "UNDER_REVIEW"],
    CLOSED: ["UNDER_REVIEW"],
    CANCELLED: [],
  };

  async function initDashboard() {
    const user = await window.Auth.requireAuth(["ADMIN"]);
    if (!user) return;

    const specStatsEl = document.getElementById("admin-specialist-stats");
    const statsEl = document.getElementById("admin-stats");
    const aiModeEl = document.getElementById("admin-ai-mode-section");
    const breakdownsEl = document.getElementById("admin-breakdowns");
    const usersEl = document.getElementById("admin-users-list");
    const roleFilter = document.getElementById("user-role-filter");

    function implStatusBadge(st) {
      const s = String(st || "").toUpperCase();
      if (s === "IMPLEMENTED") return renderBadge("IMPLEMENTED", "badge-green");
      if (s === "NOT IMPLEMENTED") return renderBadge("NOT IMPLEMENTED", "badge-neutral");
      if (s === "UNDER DEVELOPMENT") return renderBadge("UNDER DEVELOPMENT", "badge-amber");
      return renderBadge(s, "badge-amber");
    }

    async function loadAiModeSection() {
      if (!aiModeEl) return;
      try {
        const cfg = await window.API.get("/api/admin/ai-mode");
        const activeBadge =
          cfg.active_mode === "GEMINI_DEMO"
            ? renderBadge("IMPLEMENTED", "badge-green")
            : renderBadge("UNDER DEVELOPMENT", "badge-amber");

        const cardsHtml = (cfg.modes || [])
          .map((m) => {
            const isActive = m.id === cfg.active_mode;
            const isImpl = m.status === "IMPLEMENTED";
            const borderColor = isActive ? "var(--green-700)" : "var(--border)";
            const bgColor = isActive ? "var(--green-50, #f1f8f3)" : "#fff";
            return `
              <div style="border:2px solid ${borderColor};background:${bgColor};border-radius:var(--radius-md);padding:1rem;display:flex;flex-direction:column;justify-content:space-between;gap:0.75rem;">
                <div>
                  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.4rem;">
                    <strong style="font-size:0.98rem;">${escapeHtml(m.label)}</strong>
                    <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
                      ${isActive ? renderBadge("ACTIVE", "badge-green") : ""}
                      ${renderBadge(isImpl ? "IMPLEMENTED" : "UNDER DEVELOPMENT", isImpl ? "badge-green" : "badge-amber")}
                    </div>
                  </div>
                  <div class="form-hint" style="margin-bottom:0.35rem;">
                    <strong>Provider:</strong> ${escapeHtml(m.provider)}
                    ${m.model_name ? `<br /><strong>Model:</strong> ${escapeHtml(m.model_name)}` : ""}
                  </div>
                  <p style="font-size:0.86rem;margin:0;color:var(--text-main);line-height:1.45;">${escapeHtml(m.description)}</p>
                </div>
                <div>
                  ${
                    isActive
                      ? `<button type="button" class="btn btn-secondary btn-sm" disabled>Currently Active</button>`
                      : `<button type="button" class="btn btn-primary btn-sm" data-switch-ai-mode="${escapeHtml(m.id)}" data-mode-label="${escapeHtml(m.label)}">Switch to ${escapeHtml(m.label)}</button>`
                  }
                </div>
              </div>
            `;
          })
          .join("");

        const implRowsHtml = (cfg.implementation_status || [])
          .map(
            (item) => `<tr>
              <td>${escapeHtml(item.component)}</td>
              <td>${implStatusBadge(item.status)}</td>
            </tr>`
          )
          .join("");

        aiModeEl.innerHTML = `
          <div class="card" style="margin-bottom:1.25rem;">
            <div class="card-header">
              <div>
                <h2>AI Analysis Configuration</h2>
                <div class="form-hint">
                  Current AI Analysis Mode: <strong>${escapeHtml(cfg.active_label)}</strong>
                  ${cfg.updated_at ? ` &middot; Updated ${escapeHtml(formatDateTime(cfg.updated_at))}` : ""}
                </div>
              </div>
              ${activeBadge}
            </div>
            <div class="card-body">
              <div id="admin-ai-mode-alert"></div>
              <div class="two-col-grid" style="margin-bottom:1.15rem;align-items:stretch;">
                ${cardsHtml}
              </div>
              <div style="border-top:1px solid var(--border);padding-top:1rem;">
                <h3 style="font-size:0.95rem;margin:0 0 0.65rem;">Implementation Status</h3>
                <div class="table-wrap">
                  <table>
                    <thead><tr><th>Component</th><th>Status</th></tr></thead>
                    <tbody>${implRowsHtml}</tbody>
                  </table>
                </div>
                <p class="form-hint" style="margin:0.55rem 0 0;">
                  This mode is stored persistently on the backend database. Switching to CNN / YOLO Development Mode never calls Gemini and never creates fake predictions; historical Gemini analyses remain preserved.
                </p>
              </div>
            </div>
          </div>
        `;

        aiModeEl.querySelectorAll("[data-switch-ai-mode]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const targetMode = btn.dataset.switchAiMode;
            const targetLabel = btn.dataset.modeLabel || targetMode;
            const confirmMsg =
              targetMode === "CNN_YOLO_DEVELOPMENT"
                ? "Switch the global AI Analysis Mode to CNN / YOLO Development Mode? While active, Gemini API calls will be disabled and farmers will see an Under Development notice. Existing Gemini history will remain preserved."
                : "Switch the global AI Analysis Mode back to Gemini Demo Mode? Farmers will be able to trigger preliminary Gemini crop image analysis again.";

            const ok = await confirmDialog({
              title: `Switch to ${targetLabel}`,
              message: confirmMsg,
              confirmText: "Confirm Switch",
              cancelText: "Cancel",
            });
            if (!ok) return;

            btn.disabled = true;
            btn.textContent = "Updating...";
            clearAlert("admin-ai-mode-alert");
            try {
              await window.API.put("/api/admin/ai-mode", { mode: targetMode });
              await loadAiModeSection();
              showAlert(
                "admin-ai-mode-alert",
                `Global AI Analysis Mode updated to ${targetLabel}.`,
                "success"
              );
            } catch (err) {
              showAlert(
                "admin-ai-mode-alert",
                err.message || "Failed to update global AI analysis mode."
              );
              btn.disabled = false;
              btn.textContent = `Switch to ${targetLabel}`;
            }
          });
        });
      } catch (err) {
        aiModeEl.innerHTML = `<div class="alert alert-error" style="margin-bottom:1.25rem;">${escapeHtml(err.message || "Failed to load AI Analysis Configuration.")}</div>`;
      }
    }

    async function loadUsers() {
      setLoadingHtml(usersEl, "Loading users...");
      try {
        const role = roleFilter.value;
        const qs = role ? `?role=${encodeURIComponent(role)}` : "";
        const users = await window.API.get(`/api/admin/users${qs}`);
        usersEl.innerHTML = users.length
          ? `<div class="table-wrap"><table>
              <thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Verification</th><th>Joined</th></tr></thead>
              <tbody>
                ${users
                  .map(
                    (u) => `<tr>
                      <td>#${u.id}</td>
                      <td><strong>${escapeHtml(u.full_name)}</strong></td>
                      <td>${escapeHtml(u.email)}</td>
                      <td>${renderBadge(u.role, "badge-blue")}</td>
                      <td>${u.is_active ? renderBadge("Active", "badge-green") : renderBadge("Inactive", "badge-red")}</td>
                      <td>${u.verification_status ? renderBadge(humanStatus(u.verification_status), statusBadgeClass(u.verification_status)) : "—"}</td>
                      <td>${escapeHtml(formatDate(u.created_at))}</td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table></div>`
          : `<div class="empty-state">No users found for this role filter.</div>`;
      } catch (err) {
        showAlert("admin-dash-alert", err.message || "Failed to load users.");
        usersEl.innerHTML = "";
      }
    }

    try {
      const stats = await window.API.get("/api/admin/stats");
      const totalUsers = Object.values(stats.users_by_role || {}).reduce((a, b) => a + b, 0);
      const pendingSpecs =
        (stats.specialists_by_status.PENDING || 0) +
        (stats.specialists_by_status.UNDER_REVIEW || 0) +
        (stats.specialists_by_status.MORE_INFORMATION_REQUIRED || 0);

      if (specStatsEl) {
        specStatsEl.innerHTML = renderSpecialistSummaryCards(stats.specialists_by_status);
      }

      statsEl.innerHTML = `
        <div class="stat-card"><div class="stat-label">Total Users</div><div class="stat-value">${totalUsers}</div><div class="stat-sub">Farmers: ${stats.users_by_role.FARMER || 0} &middot; Specialists: ${stats.users_by_role.SPECIALIST || 0}</div></div>
        <div class="stat-card"><div class="stat-label">Active Queue (Review)</div><div class="stat-value">${pendingSpecs}</div><div class="stat-sub">Approved: ${stats.specialists_by_status.APPROVED || 0}</div></div>
        <div class="stat-card"><div class="stat-label">Crop Reports</div><div class="stat-value">${stats.total_reports}</div><div class="stat-sub">Submitted by farmers</div></div>
        <div class="stat-card"><div class="stat-label">Consultation Cases</div><div class="stat-value">${stats.total_cases}</div><div class="stat-sub">Total messages: ${stats.total_messages}</div></div>
      `;

      const renderKvRows = (obj) =>
        Object.entries(obj || {})
          .map(
            ([k, v]) =>
              `<div class="kv-item" style="display:flex;justify-content:space-between;align-items:center;"><span class="kv-label">${escapeHtml(humanStatus(k))}</span><strong>${escapeHtml(v)}</strong></div>`
          )
          .join("");

      const aiStats = await window.API.get("/api/admin/ai-analyses/stats").catch(() => null);
      const aiCardHtml = aiStats
        ? `<div class="card">
             <div class="card-header"><h3>Gemini AI Analysis Oversight</h3>${renderBadge(aiStats.gemini_enabled && aiStats.gemini_configured ? "Configured" : aiStats.gemini_enabled ? "API Key Missing" : "Disabled", aiStats.gemini_configured ? "badge-green" : "badge-amber")}</div>
             <div class="card-body">
               <div class="kv-grid">
                 <div class="kv-item"><div class="kv-label">Configured Model</div><div class="kv-value">${escapeHtml(aiStats.configured_model)}</div></div>
                 <div class="kv-item"><div class="kv-label">Total Analyses</div><div class="kv-value">${escapeHtml(aiStats.total_analyses)}</div></div>
               </div>
               <div class="form-hint" style="margin-top:0.55rem;">By status: ${escapeHtml(JSON.stringify(aiStats.by_status))}</div>
             </div>
           </div>`
        : "";

      breakdownsEl.innerHTML = `
        <div class="card"><div class="card-header"><h3>Specialists by Status</h3></div><div class="card-body">${renderKvRows(stats.specialists_by_status)}</div></div>
        <div class="card"><div class="card-header"><h3>Cases by Status</h3></div><div class="card-body">${renderKvRows(stats.cases_by_status)}</div></div>
        ${aiCardHtml}
      `;
    } catch (err) {
      showAlert("admin-dash-alert", err.message || "Failed to load platform stats.");
    }

    roleFilter.addEventListener("change", loadUsers);
    await Promise.all([loadAiModeSection(), loadUsers()]);
  }

  async function initSpecialists() {
    const user = await window.Auth.requireAuth(["ADMIN"]);
    if (!user) return;

    const summaryEl = document.getElementById("spec-summary-cards");
    const statusFilter = document.getElementById("spec-status-filter");
    const searchInput = document.getElementById("spec-search");
    const specFilter = document.getElementById("spec-specialisation-filter");
    const districtFilter = document.getElementById("spec-district-filter");
    const applyBtn = document.getElementById("spec-filter-apply");
    const resetBtn = document.getElementById("spec-filter-reset");
    const listEl = document.getElementById("admin-spec-list");

    async function loadSummary() {
      if (!summaryEl) return;
      try {
        const stats = await window.API.get("/api/admin/stats");
        summaryEl.innerHTML = renderSpecialistSummaryCards(stats.specialists_by_status);
      } catch (_err) {
        summaryEl.innerHTML = "";
      }
    }

    async function loadList() {
      setLoadingHtml(listEl, "Loading specialist applications...");
      clearAlert("admin-spec-alert");
      try {
        const params = new URLSearchParams();
        if (statusFilter && statusFilter.value) params.set("status", statusFilter.value);
        if (specFilter && specFilter.value.trim()) params.set("specialisation", specFilter.value.trim());
        if (districtFilter && districtFilter.value.trim()) params.set("district", districtFilter.value.trim());
        if (searchInput && searchInput.value.trim()) params.set("q", searchInput.value.trim());
        const qs = params.toString() ? `?${params.toString()}` : "";
        const apps = await window.API.get(`/api/admin/specialists${qs}`);
        if (!apps.length) {
          listEl.innerHTML = `<div class="empty-state">No specialist applications match these filters.</div>`;
          return;
        }
        listEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead>
              <tr>
                <th>Specialist Name</th>
                <th>Email</th>
                <th>Qualification</th>
                <th>Specialization</th>
                <th>District</th>
                <th>Submission Date</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${apps
                .map(
                  (a) => `<tr>
                    <td><strong>${escapeHtml(a.user.full_name)}</strong><div class="form-hint">App #${a.profile.id}</div></td>
                    <td>${escapeHtml(a.user.email)}</td>
                    <td>${escapeHtml(a.profile.qualification)}</td>
                    <td>${escapeHtml(a.profile.specialisation)}</td>
                    <td>${escapeHtml(a.profile.district || "—")}</td>
                    <td>${escapeHtml(formatDate(a.profile.created_at))}</td>
                    <td>${renderBadge(humanStatus(a.profile.verification_status), statusBadgeClass(a.profile.verification_status))}</td>
                    <td><a class="btn btn-primary btn-sm" href="admin-specialist-detail.html?profileId=${a.profile.id}">View Application</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
      } catch (err) {
        showAlert("admin-spec-alert", err.message || "Failed to load specialist applications.");
        listEl.innerHTML = "";
      }
    }

    if (statusFilter) statusFilter.addEventListener("change", loadList);
    if (applyBtn) applyBtn.addEventListener("click", loadList);
    [searchInput, specFilter, districtFilter].forEach((el) => {
      if (el) {
        el.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            loadList();
          }
        });
      }
    });
    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        if (statusFilter) statusFilter.value = "";
        if (searchInput) searchInput.value = "";
        if (specFilter) specFilter.value = "";
        if (districtFilter) districtFilter.value = "";
        loadList();
      });
    }

    await Promise.all([loadSummary(), loadList()]);
  }

  async function initSpecialistDetail() {
    const user = await window.Auth.requireAuth(["ADMIN"]);
    if (!user) return;

    const profileId = Number(window.Utils.getQueryParam("profileId"));
    const detailEl = document.getElementById("admin-spec-detail");
    if (!profileId) {
      detailEl.innerHTML = `<div class="alert alert-error">Missing specialist application ID in URL.</div>`;
      return;
    }

    async function submitDecision(newStatus, label) {
      clearAlert("admin-spec-detail-alert");
      const reasonEl = document.getElementById("verify-reason");
      const remarksEl = document.getElementById("verify-remarks");
      const reason = reasonEl ? reasonEl.value.trim() : "";
      const remarks = remarksEl ? remarksEl.value.trim() : "";

      const needsReason = ["REJECTED", "MORE_INFORMATION_REQUIRED", "SUSPENDED"].includes(newStatus);
      if (needsReason && !reason) {
        showAlert(
          "admin-spec-detail-alert",
          `A clear reason is required to perform "${label}".`
        );
        if (reasonEl) reasonEl.focus();
        return;
      }

      const confirmMsgs = {
        APPROVED: "Confirm manual verification approval? This specialist will gain access to the specialist dashboard and farmer consultation cases.",
        REJECTED: "Confirm rejection of this specialist application? They will not be granted specialist dashboard access.",
        MORE_INFORMATION_REQUIRED: "Request additional information or clearer documents from this specialist? Access remains disabled until approved.",
        SUSPENDED: "Confirm suspension of this approved specialist? Their access to consultation cases will be revoked immediately.",
        UNDER_REVIEW: "Mark this specialist application as Under Review?",
      };

      const ok = await confirmDialog({
        title: `Confirm: ${label}`,
        message: confirmMsgs[newStatus] || `Update verification status to ${humanStatus(newStatus)}?`,
        confirmText: label,
        cancelText: "Cancel",
      });
      if (!ok) return;

      const actionBtns = detailEl.querySelectorAll("[data-verify-action]");
      actionBtns.forEach((b) => { b.disabled = true; });
      try {
        await window.API.patch(`/api/admin/specialists/${profileId}/verification`, {
          new_status: newStatus,
          reason: reason || null,
          remarks: remarks || null,
        });
        await loadDetail();
        showAlert(
          "admin-spec-detail-alert",
          `Application status updated to ${humanStatus(newStatus)} and recorded in the audit log.`,
          "success"
        );
      } catch (err) {
        showAlert("admin-spec-detail-alert", err.message || "Verification update failed.");
        actionBtns.forEach((b) => { b.disabled = false; });
      }
    }

    async function loadDetail() {
      setLoadingHtml(detailEl, `Loading specialist application #${profileId}...`);
      try {
        const data = await window.API.get(`/api/admin/specialists/${profileId}`);
        const u = data.user;
        const p = data.profile;
        const allowedNext = VERIFICATION_TRANSITIONS[p.verification_status] || [];

        const docsHtml =
          p.documents && p.documents.length
            ? `<div class="table-wrap"><table>
                <thead><tr><th>Document Name</th><th>Type</th><th>Size</th><th>Uploaded</th><th>Actions</th></tr></thead>
                <tbody>
                  ${p.documents
                    .map(
                      (d) => `<tr>
                        <td><strong>${escapeHtml(d.original_filename)}</strong></td>
                        <td>${escapeHtml(humanStatus(d.document_type))}</td>
                        <td>${escapeHtml(formatBytes(d.file_size_bytes))}</td>
                        <td>${escapeHtml(formatDateTime(d.uploaded_at))}</td>
                        <td style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                          <button type="button" class="btn btn-primary btn-sm" data-admin-doc-preview="${d.id}" data-profile="${p.id}" data-name="${escapeHtml(d.original_filename)}">Preview</button>
                          <button type="button" class="btn btn-secondary btn-sm" data-admin-doc-download="${d.id}" data-profile="${p.id}" data-name="${escapeHtml(d.original_filename)}">Download</button>
                        </td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table></div>`
            : `<p class="form-hint" style="margin:0;">No documents uploaded.</p>`;

        const histHtml =
          data.verification_history && data.verification_history.length
            ? `<ul class="timeline">${data.verification_history
                .map(
                  (h) => `<li><strong>${escapeHtml(humanStatus(h.previous_status || "NEW"))} &rarr; ${escapeHtml(humanStatus(h.new_status))}</strong>
                    <div class="form-hint">${escapeHtml(h.admin_name || `Admin #${h.admin_id ?? "—"}`)} &middot; ${escapeHtml(formatDateTime(h.decided_at))}</div>
                    ${h.reason ? `<div style="font-size:0.86rem;margin-top:0.2rem;"><strong>Reason:</strong> ${escapeHtml(h.reason)}</div>` : ""}
                    ${h.remarks ? `<div style="font-size:0.86rem;margin-top:0.15rem;"><strong>Remarks:</strong> ${escapeHtml(h.remarks)}</div>` : ""}
                  </li>`
                )
                .join("")}</ul>`
            : `<p class="form-hint" style="margin:0;">No verification decisions recorded yet.</p>`;

        const actionDefs = [
          { status: "UNDER_REVIEW", label: "Mark Under Review", cls: "btn-secondary" },
          { status: "APPROVED", label: "Approve Specialist", cls: "btn-primary" },
          { status: "MORE_INFORMATION_REQUIRED", label: "Request More Information", cls: "btn-secondary" },
          { status: "REJECTED", label: "Reject Application", cls: "btn-danger" },
          { status: "SUSPENDED", label: "Suspend Specialist", cls: "btn-danger" },
        ];
        const availableBtns = actionDefs
          .filter((a) => allowedNext.includes(a.status))
          .map(
            (a) =>
              `<button type="button" class="btn ${a.cls} btn-sm" data-verify-action="${a.status}" data-verify-label="${escapeHtml(a.label)}">${escapeHtml(a.label)}</button>`
          )
          .join("");

        detailEl.innerHTML = `
          <div class="card" style="margin-bottom:1.25rem;">
            <div class="card-header">
              <div>
                <h2>${escapeHtml(u.full_name)} (Application #${p.id})</h2>
                <div class="form-hint">${escapeHtml(u.email)} &middot; ${escapeHtml(u.phone_number || "No phone")} &middot; Registered ${escapeHtml(formatDateTime(p.created_at))}</div>
              </div>
              ${renderBadge(humanStatus(p.verification_status), statusBadgeClass(p.verification_status))}
            </div>
            <div class="card-body">
              <div class="two-col-grid" style="margin-bottom:1rem;">
                <div>
                  <h3 style="font-size:0.95rem;margin:0 0 0.5rem;">Personal Details</h3>
                  <div class="kv-grid">
                    <div class="kv-item"><div class="kv-label">Full Name</div><div class="kv-value">${escapeHtml(u.full_name)}</div></div>
                    <div class="kv-item"><div class="kv-label">Email</div><div class="kv-value">${escapeHtml(u.email)}</div></div>
                    <div class="kv-item"><div class="kv-label">Contact Number</div><div class="kv-value">${escapeHtml(u.phone_number || "—")}</div></div>
                    <div class="kv-item"><div class="kv-label">State / District</div><div class="kv-value">${escapeHtml([p.district, p.state].filter(Boolean).join(", ") || "Not provided")}</div></div>
                  </div>
                </div>
                <div>
                  <h3 style="font-size:0.95rem;margin:0 0 0.5rem;">Professional Qualifications</h3>
                  <div class="kv-grid">
                    <div class="kv-item"><div class="kv-label">Qualification</div><div class="kv-value">${escapeHtml(p.qualification)}</div></div>
                    <div class="kv-item"><div class="kv-label">Institution / University</div><div class="kv-value">${escapeHtml(p.institution_name)}</div></div>
                    <div class="kv-item"><div class="kv-label">Specialization</div><div class="kv-value">${escapeHtml(p.specialisation)}</div></div>
                    <div class="kv-item"><div class="kv-label">Graduation Year</div><div class="kv-value">${escapeHtml(p.graduation_year || "Not provided")}</div></div>
                    <div class="kv-item"><div class="kv-label">Experience</div><div class="kv-value">${p.years_of_experience} year(s)</div></div>
                    <div class="kv-item"><div class="kv-label">Certificate / Reg ID</div><div class="kv-value">${escapeHtml(p.certificate_id)}</div></div>
                  </div>
                </div>
              </div>

              <div class="kv-grid" style="margin-bottom:0.9rem;">
                <div class="kv-item"><div class="kv-label">Submission Date</div><div class="kv-value">${escapeHtml(formatDateTime(p.created_at))}</div></div>
                <div class="kv-item"><div class="kv-label">Last Updated / Review</div><div class="kv-value">${escapeHtml(formatDateTime(p.updated_at || p.verified_at))}</div></div>
                <div class="kv-item"><div class="kv-label">Verified At</div><div class="kv-value">${escapeHtml(formatDateTime(p.verified_at))}</div></div>
                ${p.suspended_at ? `<div class="kv-item"><div class="kv-label">Suspended At</div><div class="kv-value">${escapeHtml(formatDateTime(p.suspended_at))}</div></div>` : ""}
              </div>

              ${p.additional_details ? `<div style="margin-bottom:0.85rem;"><div class="kv-label">Relevant Expertise / Additional Details</div><p style="margin:0.2rem 0 0;">${escapeHtml(p.additional_details)}</p></div>` : ""}
              ${p.suspension_reason ? `<div class="alert alert-error" style="font-size:0.86rem;"><strong>Suspension Reason:</strong> ${escapeHtml(p.suspension_reason)}</div>` : ""}
              ${p.last_decision_reason && !p.suspension_reason ? `<div class="alert alert-warning" style="font-size:0.86rem;"><strong>Latest Decision Reason:</strong> ${escapeHtml(p.last_decision_reason)}</div>` : ""}
              ${p.admin_notes ? `<div class="alert alert-info" style="font-size:0.86rem;"><strong>Internal Admin Remarks:</strong> ${escapeHtml(p.admin_notes)}</div>` : ""}

              <h3 style="font-size:0.95rem;margin:1rem 0 0.5rem;">Submitted Qualification Documents (Private)</h3>
              <p class="form-hint" style="margin:0 0 0.55rem;">Documents are served only via authenticated administrator endpoints and never sent to AI for automatic approval.</p>
              ${docsHtml}
            </div>
          </div>

          <div class="two-col-grid">
            <div class="card">
              <div class="card-header"><h3>Manual Verification Actions</h3></div>
              <div class="card-body">
                ${
                  availableBtns
                    ? `
                        <div class="form-group">
                          <label for="verify-reason">Reason (required for Reject, Request More Info, or Suspend)</label>
                          <textarea id="verify-reason" maxlength="2000" placeholder="Explain clearly what is missing, invalid, or why access is being suspended..."></textarea>
                        </div>
                        <div class="form-group">
                          <label for="verify-remarks">Internal Admin Remarks (optional)</label>
                          <textarea id="verify-remarks" maxlength="2000" placeholder="Internal verification notes against institutional records..."></textarea>
                        </div>
                        <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">${availableBtns}</div>
                      `
                    : `<p class="form-hint" style="margin:0;">No further status transitions allowed from ${escapeHtml(humanStatus(p.verification_status))}.</p>`
                }
              </div>
            </div>

            <div class="card">
              <div class="card-header"><h3>Verification Audit History</h3></div>
              <div class="card-body">${histHtml}</div>
            </div>
          </div>
        `;

        detailEl.querySelectorAll("[data-admin-doc-preview]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const docId = btn.dataset.adminDocPreview;
            const pid = btn.dataset.profile;
            const name = btn.dataset.name;
            btn.disabled = true;
            try {
              const res = await window.API.getBlob(`/api/admin/specialists/${pid}/documents/${docId}`);
              showBlobModal(`Private Document — ${name}`, res.blobUrl, res.contentType, name);
            } catch (err) {
              showAlert("admin-spec-detail-alert", err.message || "Failed to load document.");
            } finally {
              btn.disabled = false;
            }
          });
        });

        detailEl.querySelectorAll("[data-admin-doc-download]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const docId = btn.dataset.adminDocDownload;
            const pid = btn.dataset.profile;
            const name = btn.dataset.name;
            btn.disabled = true;
            try {
              const res = await window.API.getBlob(`/api/admin/specialists/${pid}/documents/${docId}`);
              const a = document.createElement("a");
              a.href = res.blobUrl;
              a.download = name || "qualification-document";
              document.body.appendChild(a);
              a.click();
              a.remove();
              setTimeout(() => URL.revokeObjectURL(res.blobUrl), 5000);
            } catch (err) {
              showAlert("admin-spec-detail-alert", err.message || "Failed to download document.");
            } finally {
              btn.disabled = false;
            }
          });
        });

        detailEl.querySelectorAll("[data-verify-action]").forEach((btn) => {
          btn.addEventListener("click", () => {
            submitDecision(btn.dataset.verifyAction, btn.dataset.verifyLabel || btn.dataset.verifyAction);
          });
        });
      } catch (err) {
        detailEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message || "Unable to load application details.")}</div>`;
      }
    }

    await loadDetail();
  }

  async function initCases() {
    const user = await window.Auth.requireAuth(["ADMIN"]);
    if (!user) return;

    const statusFilter = document.getElementById("admin-case-status-filter");
    const cropFilter = document.getElementById("admin-case-crop-filter");
    const listEl = document.getElementById("admin-cases-list");
    const detailEl = document.getElementById("admin-case-detail");
    let approvedSpecialists = [];
    let activeImgUrl = null;

    async function loadApprovedSpecialists() {
      try {
        approvedSpecialists = await window.API.get("/api/admin/specialists?status=APPROVED");
      } catch (_e) {
        approvedSpecialists = [];
      }
    }

    async function loadCaseDetail(caseId) {
      if (activeImgUrl) {
        URL.revokeObjectURL(activeImgUrl);
        activeImgUrl = null;
      }
      setLoadingHtml(detailEl, `Loading case #${caseId}...`);
      try {
        const c = await window.API.get(`/api/admin/cases/${caseId}`);
        const allowedNext = ADMIN_CASE_TRANSITIONS[c.status] || [];
        const canReassign = !["CLOSED", "CANCELLED"].includes(c.status);
        const eligibleTargets = approvedSpecialists.filter((s) => s.user.id !== c.specialist_id);

        const histHtml =
          c.history && c.history.length
            ? `<ul class="timeline">${c.history
                .map(
                  (h) => `<li><strong>${escapeHtml(humanStatus(h.event_type))}</strong> ${
                    h.previous_status || h.new_status
                      ? `(${escapeHtml(h.previous_status || "—")} → ${escapeHtml(h.new_status || "—")})`
                      : ""
                  }
                  <div class="form-hint">Actor #${h.actor_user_id ?? "—"} &middot; Spec: ${h.previous_specialist_id ?? "none"} → ${h.new_specialist_id ?? "none"} &middot; ${escapeHtml(formatDateTime(h.created_at))}</div>
                  ${h.notes ? `<div style="font-size:0.84rem;">${escapeHtml(h.notes)}</div>` : ""}
                  </li>`
                )
                .join("")}</ul>`
            : `<p class="form-hint" style="margin:0;">No case history.</p>`;

        const msgsHtml =
          c.messages && c.messages.length
            ? `<div class="message-thread">${c.messages
                .map(
                  (m) => `<div class="msg-bubble msg-other" style="max-width:100%;">
                    <div class="msg-meta"><strong>${escapeHtml(m.sender_name)}</strong> <span>${escapeHtml(m.sender_role)}</span> <span>${escapeHtml(formatDateTime(m.created_at))}</span></div>
                    <div>${escapeHtml(m.message_text)}</div>
                    ${m.attachment ? `<div class="adm-msg-att" data-att-url="${escapeHtml(m.attachment.download_endpoint)}" data-att-name="${escapeHtml(m.attachment.original_filename)}" style="margin-top:0.45rem;"><span class="form-hint">Loading attached photo...</span></div>` : ""}
                  </div>`
                )
                .join("")}</div>`
            : `<p class="form-hint" style="margin:0;">No messages exchanged yet.</p>`;

        detailEl.innerHTML = `
          <div class="card">
            <div class="card-header">
              <div>
                <h2>Case #${c.id} — ${escapeHtml(c.crop_report.crop_name)} (Report #${c.crop_report_id})</h2>
                <div class="form-hint">Farmer: ${escapeHtml(c.farmer.full_name)} &middot; Assigned Specialist ID: ${c.specialist_id ?? "Unassigned"}</div>
              </div>
              <div style="display:flex;gap:0.45rem;">
                ${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}
                ${renderBadge(c.priority, "badge-neutral")}
              </div>
            </div>
            <div class="card-body">
              <div id="admin-case-action-alert"></div>
              <div class="kv-grid">
                <div class="kv-item"><div class="kv-label">Growth Stage</div><div class="kv-value">${escapeHtml(c.crop_report.growth_stage)}</div></div>
                <div class="kv-item"><div class="kv-label">Location</div><div class="kv-value">${escapeHtml([c.crop_report.district, c.crop_report.state].filter(Boolean).join(", ") || "—")}</div></div>
                <div class="kv-item"><div class="kv-label">Symptoms</div><div class="kv-value">${escapeHtml(c.crop_report.symptom_description)}</div></div>
                <div class="kv-item"><div class="kv-label">Evidence Photo</div><div class="kv-value" id="admin-img-slot">${c.image_download_endpoint ? "Loading..." : "None"}</div></div>
              </div>
            </div>
          </div>

          <div class="two-col-grid">
            <div class="card">
              <div class="card-header"><h3>Reassign Specialist</h3></div>
              <div class="card-body">
                ${
                  canReassign && eligibleTargets.length
                    ? `<form id="admin-reassign-form">
                         <div class="form-group">
                           <label for="reassign-target">Approved Specialist</label>
                           <select id="reassign-target" required>
                             ${eligibleTargets.map((s) => `<option value="${s.user.id}">${escapeHtml(s.user.full_name)} (${escapeHtml(s.profile.specialisation)})</option>`).join("")}
                           </select>
                         </div>
                         <div class="form-group">
                           <label for="reassign-notes">Reassignment Notes</label>
                           <input type="text" id="reassign-notes" maxlength="1500" placeholder="Reason for reassignment..." />
                         </div>
                         <button type="submit" class="btn btn-primary btn-sm">Reassign Case</button>
                       </form>`
                    : `<p class="form-hint" style="margin:0;">${canReassign ? "No other APPROVED specialists available for reassignment." : `Cannot reassign a ${humanStatus(c.status)} case.`}</p>`
                }
              </div>
            </div>

            <div class="card">
              <div class="card-header"><h3>Admin Status Override</h3></div>
              <div class="card-body">
                ${
                  allowedNext.length
                    ? `<form id="admin-status-form">
                         <div class="form-group">
                           <label for="admin-new-status">New Valid Status</label>
                           <select id="admin-new-status">
                             ${allowedNext.map((st) => `<option value="${st}">${escapeHtml(humanStatus(st))}</option>`).join("")}
                           </select>
                         </div>
                         <div class="form-group">
                           <label for="admin-status-notes">Notes</label>
                           <input type="text" id="admin-status-notes" maxlength="1500" placeholder="Admin status update reason..." />
                         </div>
                         <button type="submit" class="btn btn-secondary btn-sm">Update Status</button>
                       </form>`
                    : `<p class="form-hint" style="margin:0;">Terminal status (${escapeHtml(humanStatus(c.status))}). No transitions allowed.</p>`
                }
              </div>
            </div>
          </div>

          <div class="two-col-grid">
            <div class="card">
              <div class="card-header"><h3>Weather &amp; Risk Summary</h3></div>
              <div class="card-body">
                ${renderWeatherSummary(c.weather_observations)}
                <div style="margin-top:1rem;">
                  ${
                    c.environmental_risk_assessments && c.environmental_risk_assessments.length
                      ? c.environmental_risk_assessments.map(renderEvidenceRiskBlock).join("")
                      : `<p class="form-hint" style="margin:0;">No risk assessments stored.</p>`
                  }
                </div>
              </div>
            </div>

            <div>
              <div class="card"><div class="card-header"><h3>Assignment &amp; Status History</h3></div><div class="card-body">${histHtml}</div></div>
              <div class="card"><div class="card-header"><h3>Case Messages (${c.messages.length})</h3></div><div class="card-body">${msgsHtml}</div></div>
            </div>
          </div>
        `;

        detailEl.querySelectorAll(".adm-msg-att").forEach(async (slot) => {
          try {
            const res = await window.API.getBlob(slot.dataset.attUrl);
            slot.innerHTML = `<img src="${res.blobUrl}" alt="${escapeHtml(slot.dataset.attName)}" style="max-height:160px;border-radius:6px;border:1px solid var(--border);" />`;
          } catch (_e) {
            slot.innerHTML = `<span class="form-hint">Unable to load attached photo.</span>`;
          }
        });

        if (c.image_download_endpoint) {
          try {
            const blobRes = await window.API.getBlob(c.image_download_endpoint);
            activeImgUrl = blobRes.blobUrl;
            const slot = document.getElementById("admin-img-slot");
            if (slot) {
              slot.innerHTML = `<button type="button" class="btn btn-secondary btn-sm" id="admin-open-img">View Evidence Photo</button>`;
              document.getElementById("admin-open-img").addEventListener("click", () => {
                // Clone blob url view cleanly without double-revoking activeImgUrl
                window.API.getBlob(c.image_download_endpoint).then((fresh) => {
                  showBlobModal(`Case #${c.id} Evidence Photo`, fresh.blobUrl, fresh.contentType, `case-${c.id}-evidence`);
                });
              });
            }
          } catch (_e) {
            const slot = document.getElementById("admin-img-slot");
            if (slot) slot.textContent = "Unable to load photo";
          }
        }

        const reassignForm = document.getElementById("admin-reassign-form");
        if (reassignForm) {
          reassignForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert("admin-case-action-alert");
            try {
              await window.API.post(`/api/admin/cases/${c.id}/reassign`, {
                new_specialist_id: Number(document.getElementById("reassign-target").value),
                notes: document.getElementById("reassign-notes").value.trim() || null,
              });
              await loadList(c.id);
              showAlert("admin-case-action-alert", "Case reassigned successfully and recorded in history.", "success");
            } catch (err) {
              showAlert("admin-case-action-alert", err.message || "Failed to reassign case.");
            }
          });
        }

        const statusForm = document.getElementById("admin-status-form");
        if (statusForm) {
          statusForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert("admin-case-action-alert");
            try {
              await window.API.patch(`/api/admin/cases/${c.id}/status`, {
                new_status: document.getElementById("admin-new-status").value,
                notes: document.getElementById("admin-status-notes").value.trim() || null,
              });
              await loadList(c.id);
              showAlert("admin-case-action-alert", "Case status updated.", "success");
            } catch (err) {
              showAlert("admin-case-action-alert", err.message || "Failed to update case status.");
            }
          });
        }
      } catch (err) {
        detailEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message || "Unable to load case details.")}</div>`;
      }
    }

    async function loadList(selectId = null) {
      setLoadingHtml(listEl, "Loading consultation cases...");
      try {
        const params = new URLSearchParams();
        if (statusFilter.value) params.set("status", statusFilter.value);
        if (cropFilter.value) params.set("crop_name", cropFilter.value);
        const qs = params.toString() ? `?${params.toString()}` : "";
        const cases = await window.API.get(`/api/admin/cases${qs}`);
        if (!cases.length) {
          listEl.innerHTML = `<div class="empty-state">No consultation cases match these filters.</div>`;
          detailEl.innerHTML = "";
          return;
        }
        listEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Report</th><th>Farmer</th><th>Crop</th><th>Assigned Spec</th><th>Status</th><th>Updated</th><th></th></tr></thead>
            <tbody>
              ${cases
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td>#${c.crop_report_id}</td>
                    <td>#${c.farmer_id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${c.specialist_id ? `Spec #${c.specialist_id}` : renderBadge("Unassigned", "badge-neutral")}</td>
                    <td>${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}</td>
                    <td>${escapeHtml(formatDateTime(c.updated_at))}</td>
                    <td><button type="button" class="btn btn-secondary btn-sm" data-open-admin-case="${c.id}">Inspect</button></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
        listEl.querySelectorAll("[data-open-admin-case]").forEach((btn) => {
          btn.addEventListener("click", () => loadCaseDetail(Number(btn.dataset.openAdminCase)));
        });

        const targetId = selectId && cases.some((c) => c.id === selectId) ? selectId : cases[0].id;
        await loadCaseDetail(targetId);
      } catch (err) {
        showAlert("admin-cases-alert", err.message || "Failed to load cases.");
        listEl.innerHTML = "";
      }
    }

    await loadApprovedSpecialists();
    statusFilter.addEventListener("change", () => loadList());
    cropFilter.addEventListener("change", () => loadList());
    await loadList();
  }

  return { initDashboard, initSpecialists, initSpecialistDetail, initCases };
})();
