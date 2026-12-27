/* Specialist Portal Logic */
window.SpecialistApp = (function () {
  const {
    escapeHtml,
    formatDate,
    formatDateTime,
    formatBytes,
    getQueryParam,
    statusBadgeClass,
    renderBadge,
    showAlert,
    clearAlert,
    setLoadingHtml,
    humanStatus,
    renderEvidenceRiskBlock,
    renderWeatherSummary,
    renderAiAnalysisBlock,
    renderAiModeBanner,
    renderSoilFertilizerSummary,
    showBlobModal,
  } = window.Utils;

  // Exact allowed transitions matching backend/workflows.py CASE_TRANSITIONS_BY_ROLE[SPECIALIST]
  const SPECIALIST_CASE_TRANSITIONS = {
    ACCEPTED: ["UNDER_REVIEW", "WAITING_FOR_FARMER", "RESPONDED", "RESOLVED"],
    UNDER_REVIEW: ["WAITING_FOR_FARMER", "RESPONDED", "RESOLVED"],
    WAITING_FOR_FARMER: ["UNDER_REVIEW", "RESPONDED", "RESOLVED"],
    RESPONDED: ["UNDER_REVIEW", "WAITING_FOR_FARMER", "RESOLVED"],
    RESOLVED: ["CLOSED"],
    CLOSED: [],
    CANCELLED: [],
    OPEN: [],
  };

  async function initVerification() {
    const user = await window.Auth.requireAuth(["SPECIALIST"]);
    if (!user) return;

    const container = document.getElementById("verification-content");
    setLoadingHtml(container, "Checking verification status...");

    try {
      const data = await window.API.get("/api/specialist/verification-status");
      const p = data.profile;
      const alertType =
        data.verification_status === "APPROVED"
          ? "success"
          : data.verification_status === "REJECTED" || data.verification_status === "SUSPENDED"
          ? "error"
          : "warning";

      const docsHtml =
        p.documents && p.documents.length
          ? `<div class="table-wrap"><table>
              <thead><tr><th>Document</th><th>Type</th><th>Size</th><th>Uploaded</th><th></th></tr></thead>
              <tbody>
                ${p.documents
                  .map(
                    (d) => `<tr>
                      <td><strong>${escapeHtml(d.original_filename)}</strong></td>
                      <td>${escapeHtml(humanStatus(d.document_type))}</td>
                      <td>${escapeHtml(formatBytes(d.file_size_bytes))}</td>
                      <td>${escapeHtml(formatDateTime(d.uploaded_at))}</td>
                      <td><button type="button" class="btn btn-secondary btn-sm" data-view-own-doc="${d.id}" data-doc-name="${escapeHtml(d.original_filename)}">View Document</button></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table></div>`
          : `<p class="form-hint" style="margin:0;">No documents on file.</p>`;

      const extraUploadHtml = data.can_upload_documents
        ? `<div style="margin-top:1rem;padding-top:0.9rem;border-top:1px solid var(--border);">
             <h3 style="font-size:0.95rem;margin:0 0 0.5rem;">Upload Additional Supporting Document</h3>
             <p class="form-hint" style="margin:0 0 0.65rem;">Submit clearer scans or additional certificates requested by the administrator. Files are stored privately (PDF, JPG, JPEG, PNG, WEBP; max 5 MB).</p>
             <form id="spec-extra-doc-form" style="display:flex;gap:0.65rem;flex-wrap:wrap;align-items:flex-end;">
               <div class="form-group" style="margin:0;min-width:190px;">
                 <label for="extra-doc-type">Document Type</label>
                 <select id="extra-doc-type">
                   <option value="QUALIFICATION_CERTIFICATE">Qualification Certificate</option>
                   <option value="DEGREE_CERTIFICATE">Degree Certificate</option>
                   <option value="DIPLOMA_CERTIFICATE">Diploma Certificate</option>
                   <option value="PROFESSIONAL_REGISTRATION">Professional Registration</option>
                   <option value="OTHER_SUPPORTING" selected>Other Supporting Document</option>
                 </select>
               </div>
               <div class="form-group" style="margin:0;flex:1;min-width:220px;">
                 <label for="extra-doc-file">File <span class="req">*</span></label>
                 <input type="file" id="extra-doc-file" required accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp" />
               </div>
               <button type="submit" class="btn btn-primary btn-sm" id="extra-doc-submit">Upload Document</button>
             </form>
           </div>`
        : "";

      container.innerHTML = `
        <div class="alert ${alertType === "success" ? "alert-success" : alertType === "error" ? "alert-error" : "alert-warning"}">
          <strong>Status: ${escapeHtml(humanStatus(data.verification_status))}</strong> — ${escapeHtml(data.note)}
        </div>

        ${
          data.suspension_reason
            ? `<div class="alert alert-error"><strong>Suspension Reason:</strong> ${escapeHtml(data.suspension_reason)}${data.suspended_at ? ` <span class="form-hint">(Suspended ${escapeHtml(formatDateTime(data.suspended_at))})</span>` : ""}</div>`
            : data.decision_reason
            ? `<div class="alert alert-warning"><strong>Administrator Request / Reason:</strong> ${escapeHtml(data.decision_reason)}</div>`
            : ""
        }

        ${
          data.dashboard_access_granted
            ? `<div style="margin-bottom:1.25rem;"><a href="specialist-dashboard.html" class="btn btn-primary">Go to Specialist Dashboard</a> <a href="specialist-cases.html" class="btn btn-secondary">Open Case Queue</a></div>`
            : `<div class="card"><div class="card-body"><p style="margin:0;color:var(--text-muted);">Human administrator verification is required before consultation queue and case acceptance features are unlocked. Gemini or automated tools never approve specialist accounts.</p></div></div>`
        }

        <div class="card">
          <div class="card-header">
            <h2>Submitted Professional Profile</h2>
            ${renderBadge(humanStatus(data.verification_status), statusBadgeClass(data.verification_status))}
          </div>
          <div class="card-body">
            <div class="kv-grid">
              <div class="kv-item"><div class="kv-label">Qualification</div><div class="kv-value">${escapeHtml(p.qualification)}</div></div>
              <div class="kv-item"><div class="kv-label">Institution</div><div class="kv-value">${escapeHtml(p.institution_name)}</div></div>
              <div class="kv-item"><div class="kv-label">Specialisation</div><div class="kv-value">${escapeHtml(p.specialisation)}</div></div>
              <div class="kv-item"><div class="kv-label">Experience</div><div class="kv-value">${p.years_of_experience} year(s)</div></div>
              <div class="kv-item"><div class="kv-label">Certificate / Reg ID</div><div class="kv-value">${escapeHtml(p.certificate_id)}</div></div>
              <div class="kv-item"><div class="kv-label">State / District</div><div class="kv-value">${escapeHtml([p.district, p.state].filter(Boolean).join(", ") || "Not provided")}</div></div>
              <div class="kv-item"><div class="kv-label">Graduation Year</div><div class="kv-value">${escapeHtml(p.graduation_year || "Not provided")}</div></div>
              <div class="kv-item"><div class="kv-label">Submitted On</div><div class="kv-value">${escapeHtml(formatDateTime(p.created_at))}</div></div>
            </div>
            ${p.additional_details ? `<div style="margin-top:0.85rem;"><div class="kv-label">Additional Details</div><p style="margin:0.2rem 0 0;">${escapeHtml(p.additional_details)}</p></div>` : ""}
            ${p.admin_notes ? `<div class="alert alert-info" style="margin:0.9rem 0 0;"><strong>Administrator Remarks:</strong> ${escapeHtml(p.admin_notes)}</div>` : ""}
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h2>Uploaded Qualification Documents</h2></div>
          <div class="card-body">${docsHtml}${extraUploadHtml}</div>
        </div>
      `;

      const uploadForm = document.getElementById("spec-extra-doc-form");
      if (uploadForm) {
        uploadForm.addEventListener("submit", async (e) => {
          e.preventDefault();
          clearAlert("spec-verify-alert");
          const fileInput = document.getElementById("extra-doc-file");
          const file = fileInput.files[0];
          if (!file) {
            showAlert("spec-verify-alert", "Please select a document file to upload.");
            return;
          }
          const validationErr = window.Utils.validateUploadFile(file, "document");
          if (validationErr) {
            showAlert("spec-verify-alert", validationErr);
            return;
          }
          const fd = new FormData();
          fd.append("document_type", document.getElementById("extra-doc-type").value);
          fd.append("document", file);
          const submitBtn = document.getElementById("extra-doc-submit");
          submitBtn.disabled = true;
          submitBtn.textContent = "Uploading...";
          try {
            await window.API.upload("/api/specialist/documents", fd);
            showAlert("spec-verify-alert", "Supporting document uploaded successfully for administrator review.", "success");
            await initVerification();
          } catch (err) {
            showAlert("spec-verify-alert", err.message || "Failed to upload document.");
            submitBtn.disabled = false;
            submitBtn.textContent = "Upload Document";
          }
        });
      }

      container.querySelectorAll("[data-view-own-doc]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const docId = btn.dataset.viewOwnDoc;
          const docName = btn.dataset.docName;
          btn.disabled = true;
          try {
            const res = await window.API.getBlob(`/api/specialist/documents/${docId}`);
            showBlobModal(docName, res.blobUrl, res.contentType, docName);
          } catch (err) {
            showAlert("spec-verify-alert", err.message || "Could not open document.");
          } finally {
            btn.disabled = false;
          }
        });
      });
    } catch (err) {
      showAlert("spec-verify-alert", err.message || "Failed to load verification status.");
      container.innerHTML = "";
    }
  }

  async function initDashboard() {
    const user = await window.Auth.requireAuth(["SPECIALIST"], { requireApprovedSpecialist: true });
    if (!user) return;

    const statsEl = document.getElementById("spec-stats");
    const availEl = document.getElementById("spec-avail-preview");
    const assignedEl = document.getElementById("spec-assigned-preview");
    setLoadingHtml(availEl, "Loading available cases...");
    setLoadingHtml(assignedEl, "Loading assigned cases...");

    try {
      const [dash, available, assigned] = await Promise.all([
        window.API.get("/api/specialist/dashboard"),
        window.API.get("/api/specialist/cases/available"),
        window.API.get("/api/specialist/cases/assigned"),
      ]);

      const awaiting = assigned.filter((c) => ["ACCEPTED", "UNDER_REVIEW"].includes(c.status));
      const resolved = assigned.filter((c) => ["RESOLVED", "CLOSED"].includes(c.status));

      statsEl.innerHTML = `
        <div class="stat-card"><div class="stat-label">Available Queue</div><div class="stat-value">${available.length}</div><div class="stat-sub">Unassigned OPEN cases</div></div>
        <div class="stat-card"><div class="stat-label">Total Assigned</div><div class="stat-value">${dash.assigned_cases_count}</div><div class="stat-sub">Assigned to you</div></div>
        <div class="stat-card"><div class="stat-label">Needs Review</div><div class="stat-value">${awaiting.length}</div><div class="stat-sub">Accepted / Under review</div></div>
        <div class="stat-card"><div class="stat-label">Resolved / Closed</div><div class="stat-value">${resolved.length}</div><div class="stat-sub">Completed cases</div></div>
      `;

      availEl.innerHTML = available.length
        ? `<div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Crop</th><th>Stage</th><th>Priority</th><th></th></tr></thead>
            <tbody>
              ${available
                .slice(0, 5)
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${escapeHtml(c.growth_stage)}</td>
                    <td>${escapeHtml(c.priority)}</td>
                    <td><a href="specialist-case-detail.html?caseId=${c.id}" class="btn btn-secondary btn-sm">Review</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>`
        : `<div class="empty-state">No open cases currently in the queue.</div>`;

      assignedEl.innerHTML = assigned.length
        ? `<div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Crop</th><th>Status</th><th>Updated</th><th></th></tr></thead>
            <tbody>
              ${assigned
                .slice(0, 5)
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}</td>
                    <td>${escapeHtml(formatDate(c.updated_at))}</td>
                    <td><a href="specialist-case-detail.html?caseId=${c.id}" class="btn btn-secondary btn-sm">Open</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>`
        : `<div class="empty-state">No cases assigned to you yet.</div>`;
    } catch (err) {
      showAlert("spec-dash-alert", err.message || "Failed to load dashboard.");
      availEl.innerHTML = "";
      assignedEl.innerHTML = "";
    }
  }

  async function initCases() {
    const user = await window.Auth.requireAuth(["SPECIALIST"], { requireApprovedSpecialist: true });
    if (!user) return;

    const cropFilter = document.getElementById("filter-crop");
    const statusFilter = document.getElementById("filter-status");
    const availEl = document.getElementById("available-cases-list");
    const assignedEl = document.getElementById("assigned-cases-list");

    async function loadAvailable() {
      setLoadingHtml(availEl, "Loading available queue...");
      try {
        const crop = cropFilter.value;
        const qs = crop ? `?crop_name=${encodeURIComponent(crop)}` : "";
        const cases = await window.API.get(`/api/specialist/cases/available${qs}`);
        if (!cases.length) {
          availEl.innerHTML = `<div class="empty-state">No unassigned OPEN cases match this filter.</div>`;
          return;
        }
        availEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Crop</th><th>Stage</th><th>Location</th><th>Priority</th><th>Created</th><th>Actions</th></tr></thead>
            <tbody>
              ${cases
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${escapeHtml(c.growth_stage)}</td>
                    <td>${escapeHtml([c.district, c.state].filter(Boolean).join(", ") || c.location_label || "—")}</td>
                    <td>${escapeHtml(c.priority)}</td>
                    <td>${escapeHtml(formatDate(c.created_at))}</td>
                    <td style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                      <a href="specialist-case-detail.html?caseId=${c.id}" class="btn btn-secondary btn-sm">Preview</a>
                      <button type="button" class="btn btn-primary btn-sm" data-accept-case="${c.id}">Accept</button>
                    </td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
        availEl.querySelectorAll("[data-accept-case]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const cid = Number(btn.dataset.acceptCase);
            btn.disabled = true;
            btn.textContent = "Accepting...";
            clearAlert("spec-cases-alert");
            try {
              await window.API.post(`/api/specialist/cases/${cid}/accept`, {});
              window.location.href = `specialist-case-detail.html?caseId=${cid}&accepted=1`;
            } catch (err) {
              const msg =
                err.status === 409
                  ? "This case was already accepted by another specialist or is no longer open. Refreshing queue."
                  : err.message || "Failed to accept case.";
              showAlert("spec-cases-alert", msg, err.status === 409 ? "warning" : "error");
              await Promise.all([loadAvailable(), loadAssigned()]);
            }
          });
        });
      } catch (err) {
        showAlert("spec-cases-alert", err.message || "Failed to load available cases.");
        availEl.innerHTML = "";
      }
    }

    async function loadAssigned() {
      setLoadingHtml(assignedEl, "Loading assigned cases...");
      try {
        const st = statusFilter.value;
        const qs = st ? `?status=${encodeURIComponent(st)}` : "";
        const cases = await window.API.get(`/api/specialist/cases/assigned${qs}`);
        if (!cases.length) {
          assignedEl.innerHTML = `<div class="empty-state">No assigned cases match this filter.</div>`;
          return;
        }
        assignedEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Crop</th><th>Stage</th><th>Status</th><th>Priority</th><th>Updated</th><th></th></tr></thead>
            <tbody>
              ${cases
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${escapeHtml(c.growth_stage)}</td>
                    <td>${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}</td>
                    <td>${escapeHtml(c.priority)}</td>
                    <td>${escapeHtml(formatDateTime(c.updated_at))}</td>
                    <td><a href="specialist-case-detail.html?caseId=${c.id}" class="btn btn-primary btn-sm">Review Case</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
      } catch (err) {
        showAlert("spec-cases-alert", err.message || "Failed to load assigned cases.");
        assignedEl.innerHTML = "";
      }
    }

    cropFilter.addEventListener("change", loadAvailable);
    statusFilter.addEventListener("change", loadAssigned);
    await Promise.all([loadAvailable(), loadAssigned()]);
  }

  async function initCaseDetail() {
    const user = await window.Auth.requireAuth(["SPECIALIST"], { requireApprovedSpecialist: true });
    if (!user) return;

    const caseId = Number(getQueryParam("caseId"));
    const root = document.getElementById("spec-case-root");
    if (!caseId) {
      root.innerHTML = `<div class="alert alert-error">Missing case ID in URL.</div>`;
      return;
    }

    if (getQueryParam("accepted") === "1") {
      showAlert("spec-detail-alert", "Case accepted! You are now assigned to this consultation.", "success");
    }

    let activeImgUrl = null;

    async function renderCase() {
      if (activeImgUrl) {
        URL.revokeObjectURL(activeImgUrl);
        activeImgUrl = null;
      }
      setLoadingHtml(root, `Loading case #${caseId}...`);
      try {
        const c = await window.API.get(`/api/specialist/cases/${caseId}`);
        const isUnassignedOpen = c.status === "OPEN" && c.specialist_id === null;
        const isAssignedToMe = c.specialist_id === user.id;
        const [aiAnalyses, aiMode] = await Promise.all([
          isAssignedToMe
            ? window.API.get(`/api/specialist/cases/${c.id}/ai-analyses`).catch(() => [])
            : Promise.resolve([]),
          window.API.get("/api/ai-mode").catch(() => null),
        ]);
        const isDevMode = Boolean(aiMode && aiMode.active_mode === "CNN_YOLO_DEVELOPMENT");
        const nextStatuses = SPECIALIST_CASE_TRANSITIONS[c.status] || [];
        const canMessage = isAssignedToMe && !["CLOSED", "CANCELLED"].includes(c.status);
        const canRespond = isAssignedToMe && !["CLOSED", "CANCELLED"].includes(c.status);

        const r = c.crop_report;
        const responsesHtml =
          c.specialist_responses && c.specialist_responses.length
            ? c.specialist_responses
                .map(
                  (resp) => `<div class="response-item">
                    <div style="display:flex;justify-content:space-between;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.4rem;">
                      ${renderBadge("Verified Specialist Assessment", "badge-green")}
                      <span class="form-hint">${escapeHtml(formatDateTime(resp.created_at))}</span>
                    </div>
                    <p style="margin:0 0 0.35rem;"><strong>Observations:</strong> ${escapeHtml(resp.observations)}</p>
                    ${resp.preliminary_assessment ? `<p style="margin:0 0 0.35rem;"><strong>Preliminary Assessment:</strong> ${escapeHtml(resp.preliminary_assessment)}</p>` : ""}
                    <p style="margin:0 0 0.35rem;"><strong>Recommendations:</strong> ${escapeHtml(resp.recommendations)}</p>
                    ${resp.additional_info_requested ? `<p style="margin:0 0 0.35rem;"><strong>Info Requested:</strong> ${escapeHtml(resp.additional_info_requested)}</p>` : ""}
                    ${resp.follow_up_instructions ? `<p style="margin:0;"><strong>Follow-Up:</strong> ${escapeHtml(resp.follow_up_instructions)}</p>` : ""}
                  </div>`
                )
                .join("")
            : `<div class="empty-state">No specialist responses recorded yet.</div>`;

        const msgsHtml =
          c.messages && c.messages.length
            ? c.messages
                .map(
                  (m) => `<div class="msg-bubble ${m.sender_id === user.id ? "msg-mine" : "msg-other"}">
                    <div class="msg-meta"><strong>${escapeHtml(m.sender_name)}</strong> <span>${escapeHtml(m.sender_role)}</span> <span>${escapeHtml(formatDateTime(m.created_at))}</span></div>
                    <div>${escapeHtml(m.message_text)}</div>
                    ${m.attachment ? `<div class="spec-msg-att" data-att-url="${escapeHtml(m.attachment.download_endpoint)}" data-att-name="${escapeHtml(m.attachment.original_filename)}" style="margin-top:0.45rem;"><span class="form-hint">Loading attached photo...</span></div>` : ""}
                  </div>`
                )
                .join("")
            : `<div class="empty-state" style="padding:1rem;">No messages yet.</div>`;

        const historyHtml =
          c.history && c.history.length
            ? `<ul class="timeline">${c.history
                .map(
                  (h) => `<li><strong>${escapeHtml(humanStatus(h.event_type))}</strong> ${
                    h.previous_status || h.new_status
                      ? `(${escapeHtml(h.previous_status || "—")} → ${escapeHtml(h.new_status || "—")})`
                      : ""
                  }<div class="form-hint">${escapeHtml(h.notes || "")} &middot; ${escapeHtml(formatDateTime(h.created_at))}</div></li>`
                )
                .join("")}</ul>`
            : `<p class="form-hint" style="margin:0;">No history recorded.</p>`;

        root.innerHTML = `
          <div class="card">
            <div class="card-header">
              <div>
                <h2 style="font-size:1.15rem;">Case #${c.id} — ${escapeHtml(r.crop_name)} (Report #${r.id})</h2>
                <div class="form-hint">Farmer: <strong>${escapeHtml(c.farmer.full_name)}</strong>${c.farmer.phone_number ? ` &middot; ${escapeHtml(c.farmer.phone_number)}` : ""}</div>
              </div>
              <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;">
                ${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}
                ${renderBadge(`Priority: ${c.priority}`, "badge-neutral")}
                ${isUnassignedOpen ? `<button type="button" class="btn btn-primary btn-sm" id="detail-accept-btn">Accept This Case</button>` : ""}
              </div>
            </div>
            <div class="card-body">
              <div class="kv-grid">
                <div class="kv-item"><div class="kv-label">Crop / Variety</div><div class="kv-value">${escapeHtml(r.crop_name)}${r.crop_variety ? ` (${escapeHtml(r.crop_variety)})` : ""}</div></div>
                <div class="kv-item"><div class="kv-label">Growth Stage</div><div class="kv-value">${escapeHtml(r.growth_stage)}</div></div>
                <div class="kv-item"><div class="kv-label">Sowing Date / Age</div><div class="kv-value">${escapeHtml(r.sowing_date || "—")} ${r.crop_age_days != null ? `(${r.crop_age_days} days)` : ""}</div></div>
                <div class="kv-item"><div class="kv-label">Soil Type</div><div class="kv-value">${escapeHtml(r.soil_type || "Not specified")}</div></div>
                <div class="kv-item"><div class="kv-label">Location</div><div class="kv-value">${escapeHtml([r.location_label, r.district, r.state].filter(Boolean).join(", ") || "—")}</div></div>
                <div class="kv-item"><div class="kv-label">Whitefly Observed</div><div class="kv-value">${r.whitefly_observed === true ? "Yes" : r.whitefly_observed === false ? "No" : "Not reported"}</div></div>
              </div>
              <div style="margin-top:0.85rem;">
                <div class="kv-label">Farmer-Reported Symptoms</div>
                <p style="margin:0.2rem 0 0.65rem;">${escapeHtml(r.symptom_description)}</p>
                ${r.pest_observations ? `<div class="kv-label">Pest Observations</div><p style="margin:0.2rem 0 0.65rem;">${escapeHtml(r.pest_observations)}</p>` : ""}
                ${r.additional_observations ? `<div class="kv-label">Additional Observations</div><p style="margin:0.2rem 0 0;">${escapeHtml(r.additional_observations)}</p>` : ""}
              </div>
              ${renderSoilFertilizerSummary(r, { isSpecialist: true })}
              <div style="margin-top:1rem;">
                <div class="kv-label">Crop Evidence Photograph</div>
                <div id="spec-img-slot" style="margin-top:0.4rem;">
                  ${c.image_download_endpoint ? `<div class="loading-row"><span class="spinner"></span><span>Loading evidence photo...</span></div>` : `<p class="form-hint" style="margin:0;">No crop image uploaded.</p>`}
                </div>
              </div>
            </div>
          </div>

          <div class="detail-split">
            <div>
              <div class="card">
                <div class="card-header"><h3>Weather Observations (Open-Meteo)</h3></div>
                <div class="card-body">${renderWeatherSummary(c.weather_observations)}</div>
              </div>

              <div class="card">
                <div class="card-header"><h3>Environmental Risk Assessment (Evidence-Tiered)</h3></div>
                <div class="card-body">
                  ${
                    c.environmental_risk_assessments && c.environmental_risk_assessments.length
                      ? c.environmental_risk_assessments.map(renderEvidenceRiskBlock).join("")
                      : `<div class="empty-state">No risk assessment has been run for this report yet.</div>`
                  }
                </div>
              </div>

              <div class="card">
                <div class="card-header">
                  <h3>AI Preliminary Observations (Read-Only)</h3>
                  <span class="badge badge-blue">Separate from Specialist Findings</span>
                </div>
                <div class="card-body">
                  ${renderAiModeBanner(aiMode, { role: "SPECIALIST" })}
                  ${
                    !isAssignedToMe
                      ? `<p class="form-hint" style="margin:0;">Accept this case to view any farmer-requested AI preliminary observations.</p>`
                      : aiAnalyses.length
                      ? `<div class="kv-label" style="margin-bottom:0.45rem;">${isDevMode ? "Historical Gemini Observations (Read-Only, Preserved)" : "Gemini Preliminary Observations"}</div>${aiAnalyses.map(renderAiAnalysisBlock).join("")}`
                      : isDevMode
                      ? `<p class="form-hint" style="margin:0;">No historical Gemini analyses exist for this report. Custom CNN/YOLO models are not yet available.</p>`
                      : `<div class="empty-state">No AI preliminary image analysis has been requested for this report.</div>`
                  }
                </div>
              </div>

              <div class="card">
                <div class="card-header"><h3>Previous Specialist Responses (${c.specialist_responses.length})</h3></div>
                <div class="card-body">${responsesHtml}</div>
              </div>
            </div>

            <div>
              ${
                isAssignedToMe && nextStatuses.length
                  ? `<div class="card">
                       <div class="card-header"><h3>Update Case Status</h3></div>
                       <div class="card-body">
                         <form id="spec-status-form">
                           <div class="form-group">
                             <label for="spec-new-status">Next Valid Status</label>
                             <select id="spec-new-status">
                               ${nextStatuses.map((st) => `<option value="${st}">${escapeHtml(humanStatus(st))}</option>`).join("")}
                             </select>
                           </div>
                           <div class="form-group">
                             <label for="spec-status-notes">Notes (optional)</label>
                             <input type="text" id="spec-status-notes" maxlength="1500" placeholder="Brief status note..." />
                           </div>
                           <button type="submit" class="btn btn-secondary btn-sm">Update Status</button>
                         </form>
                       </div>
                     </div>`
                  : ""
              }

              ${
                canRespond
                  ? `<div class="card">
                       <div class="card-header"><h3>Submit Specialist Response</h3></div>
                       <div class="card-body">
                         <p class="form-hint" style="margin-top:0;">Responses are permanently recorded as <strong>Verified Specialist Assessments</strong> and never overwrite earlier entries. Avoid unverified pesticide dosages.</p>
                         <form id="spec-response-form">
                           <div class="form-group">
                             <label for="resp-observations">Observations <span class="req">*</span></label>
                             <textarea id="resp-observations" required minlength="5" maxlength="4000"></textarea>
                           </div>
                           <div class="form-group">
                             <label for="resp-assessment">Preliminary Assessment</label>
                             <textarea id="resp-assessment" maxlength="2000"></textarea>
                           </div>
                           <div class="form-group">
                             <label for="resp-recommendations">Recommendations <span class="req">*</span></label>
                             <textarea id="resp-recommendations" required minlength="5" maxlength="4000"></textarea>
                           </div>
                           <div class="form-group">
                             <label for="resp-more-info">Additional Info Requested (optional — sets status to WAITING_FOR_FARMER)</label>
                             <textarea id="resp-more-info" maxlength="2000"></textarea>
                           </div>
                           <div class="form-group">
                             <label for="resp-followup">Follow-Up Instructions</label>
                             <textarea id="resp-followup" maxlength="2000"></textarea>
                           </div>
                           <div class="form-group">
                             <label class="checkbox-row"><input type="checkbox" id="resp-followup-req" /><span>Follow-up required</span></label>
                             <label class="checkbox-row" style="margin-top:0.35rem;"><input type="checkbox" id="resp-resolve" /><span>Mark case as RESOLVED</span></label>
                           </div>
                           <button type="submit" class="btn btn-primary btn-sm" id="resp-submit-btn">Save Response</button>
                         </form>
                       </div>
                     </div>`
                  : ""
              }

              ${
                canMessage
                  ? `<div class="card">
                       <div class="card-header"><h3>Messages (${c.messages.length})</h3></div>
                       <div class="card-body">
                         <div class="message-thread">${msgsHtml}</div>
                         <form id="spec-msg-form" style="margin-top:0.8rem;">
                           <div class="form-group">
                             <label for="spec-msg-input">Reply to Farmer</label>
                             <textarea id="spec-msg-input" required maxlength="2000" placeholder="Write a message..."></textarea>
                           </div>
                           <button type="submit" class="btn btn-primary btn-sm">Send Message</button>
                         </form>
                       </div>
                     </div>`
                  : ""
              }

              <div class="card">
                <div class="card-header"><h3>Case History</h3></div>
                <div class="card-body">${historyHtml}</div>
              </div>
            </div>
          </div>
        `;

        // Fetch all protected report images via Bearer blob
        const specImgSlot = document.getElementById("spec-img-slot");
        const reportImgs = Array.isArray(r.images) && r.images.length
          ? r.images.map((im) => ({
              name: im.original_filename,
              url: `/api/specialist/cases/${c.id}/images/${im.id}`,
            }))
          : c.image_download_endpoint
          ? [{ name: "Crop evidence", url: c.image_download_endpoint }]
          : [];
        if (reportImgs.length && specImgSlot) {
          specImgSlot.innerHTML = `<div style="display:flex;gap:0.75rem;flex-wrap:wrap;" id="spec-gallery"></div>`;
          const gallery = document.getElementById("spec-gallery");
          for (const im of reportImgs) {
            try {
              const blobRes = await window.API.getBlob(im.url);
              const box = document.createElement("div");
              box.className = "img-preview-box";
              box.style.marginTop = "0";
              box.style.maxWidth = "250px";
              box.innerHTML = `<img src="${blobRes.blobUrl}" alt="${escapeHtml(im.name)}" style="max-height:185px;width:100%;object-fit:cover;" /><div class="form-hint" style="margin-top:0.3rem;">${escapeHtml(im.name)}</div>`;
              gallery.appendChild(box);
            } catch (imgErr) {
              const errEl = document.createElement("div");
              errEl.className = "alert alert-error";
              errEl.textContent = imgErr.message;
              gallery.appendChild(errEl);
            }
          }
        }

        // Hydrate farmer follow-up message photo attachments
        root.querySelectorAll(".spec-msg-att").forEach(async (slot) => {
          try {
            const res = await window.API.getBlob(slot.dataset.attUrl);
            slot.innerHTML = `<img src="${res.blobUrl}" alt="${escapeHtml(slot.dataset.attName)}" style="max-height:180px;border-radius:6px;border:1px solid var(--border);" />`;
          } catch (_e) {
            slot.innerHTML = `<span class="form-hint">Unable to load attached photo.</span>`;
          }
        });

        const acceptBtn = document.getElementById("detail-accept-btn");
        if (acceptBtn) {
          acceptBtn.addEventListener("click", async () => {
            acceptBtn.disabled = true;
            try {
              await window.API.post(`/api/specialist/cases/${c.id}/accept`, {});
              showAlert("spec-detail-alert", "Case accepted successfully.", "success");
              await renderCase();
            } catch (err) {
              showAlert("spec-detail-alert", err.message || "Could not accept case.", err.status === 409 ? "warning" : "error");
              acceptBtn.disabled = false;
            }
          });
        }

        const statusForm = document.getElementById("spec-status-form");
        if (statusForm) {
          statusForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert("spec-detail-alert");
            try {
              await window.API.patch(`/api/specialist/cases/${c.id}/status`, {
                new_status: document.getElementById("spec-new-status").value,
                notes: document.getElementById("spec-status-notes").value.trim() || null,
              });
              showAlert("spec-detail-alert", "Case status updated.", "success");
              await renderCase();
            } catch (err) {
              showAlert("spec-detail-alert", err.message || "Failed to update status.");
            }
          });
        }

        const respForm = document.getElementById("spec-response-form");
        if (respForm) {
          respForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert("spec-detail-alert");
            const payload = {
              observations: document.getElementById("resp-observations").value.trim(),
              preliminary_assessment: document.getElementById("resp-assessment").value.trim() || null,
              recommendations: document.getElementById("resp-recommendations").value.trim(),
              additional_info_requested: document.getElementById("resp-more-info").value.trim() || null,
              follow_up_instructions: document.getElementById("resp-followup").value.trim() || null,
              follow_up_required: document.getElementById("resp-followup-req").checked,
              resolve_case: document.getElementById("resp-resolve").checked,
            };
            const btn = document.getElementById("resp-submit-btn");
            btn.disabled = true;
            try {
              await window.API.post(`/api/specialist/cases/${c.id}/responses`, payload);
              showAlert("spec-detail-alert", "Specialist response saved.", "success");
              await renderCase();
            } catch (err) {
              showAlert("spec-detail-alert", err.message || "Failed to save response.");
              btn.disabled = false;
            }
          });
        }

        const msgForm = document.getElementById("spec-msg-form");
        if (msgForm) {
          msgForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearAlert("spec-detail-alert");
            const text = document.getElementById("spec-msg-input").value.trim();
            if (!text) return;
            try {
              await window.API.post(`/api/specialist/cases/${c.id}/messages`, { message_text: text });
              await renderCase();
            } catch (err) {
              showAlert("spec-detail-alert", err.message || "Failed to send message.");
            }
          });
        }
      } catch (err) {
        root.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message || "Unable to load case details.")}</div>`;
      }
    }

    await renderCase();
  }

  return { initVerification, initDashboard, initCases, initCaseDetail };
})();
