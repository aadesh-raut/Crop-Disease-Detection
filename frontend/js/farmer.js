/* Farmer Portal Logic */
window.FarmerApp = (function () {
  const {
    escapeHtml,
    formatDate,
    formatDateTime,
    formatBytes,
    getQueryParam,
    statusBadgeClass,
    riskBadgeClass,
    renderBadge,
    showAlert,
    clearAlert,
    setLoadingHtml,
    validateUploadFile,
    humanStatus,
    renderEvidenceRiskBlock,
    renderWeatherSummary,
    renderAiAnalysisBlock,
    renderAiModeBanner,
    renderSoilFertilizerSummary,
    showBlobModal,
  } = window.Utils;

  async function initDashboard() {
    const user = await window.Auth.requireAuth(["FARMER"]);
    if (!user) return;

    const statsEl = document.getElementById("farmer-stats");
    const reportsEl = document.getElementById("recent-reports");
    const casesEl = document.getElementById("recent-cases");
    const risksEl = document.getElementById("recent-risks");
    setLoadingHtml(reportsEl, "Loading your crop reports...");
    setLoadingHtml(casesEl, "Loading your consultations...");

    try {
      const [reports, cases] = await Promise.all([
        window.API.get("/api/farmer/reports"),
        window.API.get("/api/farmer/cases"),
      ]);

      const activeCases = cases.filter((c) => !["RESOLVED", "CLOSED", "CANCELLED"].includes(c.status));
      const resolvedCases = cases.filter((c) => ["RESOLVED", "CLOSED"].includes(c.status));

      // Fetch assessments for up to 3 most recent reports to display real latest risk entries
      const latestAssessments = [];
      const recentSlice = reports.slice(0, 3);
      await Promise.all(
        recentSlice.map(async (r) => {
          try {
            const a = await window.API.get(`/api/farmer/reports/${r.id}/assessments`);
            if (a && Array.isArray(a.environmental_risk_assessments)) {
              a.environmental_risk_assessments.slice(0, 2).forEach((item) => {
                latestAssessments.push({ reportId: r.id, cropName: r.crop_name, ...item });
              });
            }
          } catch (_e) {
            // Skip individual assessment load failure cleanly
          }
        })
      );

      statsEl.innerHTML = `
        <div class="stat-card"><div class="stat-label">Total Crop Reports</div><div class="stat-value">${reports.length}</div><div class="stat-sub">Reports submitted by you</div></div>
        <div class="stat-card"><div class="stat-label">Active Consultations</div><div class="stat-value">${activeCases.length}</div><div class="stat-sub">Open or in progress</div></div>
        <div class="stat-card"><div class="stat-label">Resolved / Closed</div><div class="stat-value">${resolvedCases.length}</div><div class="stat-sub">Completed consultations</div></div>
        <div class="stat-card"><div class="stat-label">Recent Risk Checks</div><div class="stat-value">${latestAssessments.length}</div><div class="stat-sub">Across latest 3 reports</div></div>
      `;

      if (!reports.length) {
        reportsEl.innerHTML = `<div class="empty-state">No crop reports yet. <a href="farmer-report-create.html">Submit your first crop report</a>.</div>`;
      } else {
        reportsEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>ID</th><th>Crop</th><th>Stage</th><th>Submitted</th><th></th></tr></thead>
            <tbody>
              ${reports
                .slice(0, 5)
                .map(
                  (r) => `<tr>
                    <td>#${r.id}</td>
                    <td><strong>${escapeHtml(r.crop_name)}</strong>${r.crop_variety ? `<div class="form-hint">${escapeHtml(r.crop_variety)}</div>` : ""}</td>
                    <td>${escapeHtml(r.growth_stage)}</td>
                    <td>${escapeHtml(formatDate(r.created_at))}</td>
                    <td><a class="btn btn-secondary btn-sm" href="farmer-reports.html?reportId=${r.id}">View</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
      }

      if (!cases.length) {
        casesEl.innerHTML = `<div class="empty-state">No consultation cases yet. Open a report to request specialist review.</div>`;
      } else {
        casesEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Crop</th><th>Status</th><th></th></tr></thead>
            <tbody>
              ${cases
                .slice(0, 5)
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}</td>
                    <td><a class="btn btn-secondary btn-sm" href="farmer-consultations.html?caseId=${c.id}">Open</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
      }

      if (!latestAssessments.length) {
        risksEl.innerHTML = `<div class="empty-state">No environmental risk assessments generated yet. Open a crop report and run an Open-Meteo assessment.</div>`;
      } else {
        risksEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>Report</th><th>Disease</th><th>Environmental Risk</th><th>Assessed</th><th></th></tr></thead>
            <tbody>
              ${latestAssessments
                .sort((a, b) => new Date(b.assessed_at) - new Date(a.assessed_at))
                .slice(0, 6)
                .map(
                  (a) => `<tr>
                    <td>#${a.reportId} (${escapeHtml(a.cropName)})</td>
                    <td><strong>${escapeHtml(a.disease_name)}</strong></td>
                    <td>${renderBadge(a.environmental_risk_category, riskBadgeClass(a.environmental_risk_category))}</td>
                    <td>${escapeHtml(formatDateTime(a.assessed_at))}</td>
                    <td><a class="btn btn-ghost btn-sm" href="farmer-reports.html?reportId=${a.reportId}">Details</a></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
          <p class="form-hint" style="margin:0.75rem 0 0;">Environmental risk reflects weather suitability only — not a confirmed disease diagnosis or probability.</p>
        `;
      }
    } catch (err) {
      showAlert("farmer-alert", err.message || "Failed to load dashboard data.");
      reportsEl.innerHTML = "";
      casesEl.innerHTML = "";
      risksEl.innerHTML = "";
    }
  }

  async function initReportCreate() {
    const user = await window.Auth.requireAuth(["FARMER"]);
    if (!user) return;

    const form = document.getElementById("report-form");
    const sowingInput = document.getElementById("sowing_date");
    const ageInput = document.getElementById("crop_age_days");
    const cropSelect = document.getElementById("crop_name");
    const whiteflyGroup = document.getElementById("whitefly-group");
    const imagesInput = document.getElementById("images");
    const previewGrid = document.getElementById("images-preview-grid");
    const geoBtn = document.getElementById("use-geolocation-btn");
    const submitBtn = document.getElementById("report-submit-btn");
    const MAX_FILES = 5;
    let selectedFiles = [];

    if (window.I18N) {
      window.I18N.applyLang(user.preferred_language || window.I18N.getLang());
    }

    let cropRegistry = [];
    try {
      const regResp = await window.API.get("/api/crops", { auth: false, redirectOn401: false });
      if (regResp && Array.isArray(regResp.crops) && regResp.crops.length) {
        cropRegistry = regResp.crops;
        const currentVal = cropSelect.value;
        cropSelect.innerHTML = cropRegistry
          .map((c) => `<option value="${escapeHtml(c.name)}">${escapeHtml(c.display_name)}</option>`)
          .join("");
        if (cropRegistry.some((c) => c.name === currentVal)) {
          cropSelect.value = currentVal;
        }
      }
    } catch (_e) {
      // Fallback to static 6-crop HTML options if registry fetch fails
    }

    // Highlight crop-specific disease categories & Soybean whitefly prompt
    function updateCropHint() {
      const hint = document.getElementById("crop-vector-note");
      const diseasesHint = document.getElementById("crop-diseases-hint");
      const entry = cropRegistry.find((c) => c.name === cropSelect.value);

      if (diseasesHint && entry && Array.isArray(entry.conditions)) {
        const listStr = entry.conditions
          .map((cond) =>
            cond.scientific_name
              ? `${cond.display_name} (${cond.scientific_name})`
              : cond.display_name
          )
          .join(" · ");
        diseasesHint.textContent = `Supported categories for ${entry.display_name}: ${listStr}`;
      } else if (diseasesHint) {
        diseasesHint.textContent = "";
      }

      if (cropSelect.value === "Soybean") {
        whiteflyGroup.style.borderLeft = "3px solid var(--green-700)";
        whiteflyGroup.style.paddingLeft = "0.75rem";
        hint.textContent = "Recommended for Soybean: Yellow Mosaic Disease (MYMIV/MYMV) is transmitted by whiteflies (Bemisia tabaci). Weather alone cannot assess viral risk.";
      } else if (cropSelect.value === "Grape") {
        whiteflyGroup.style.borderLeft = "";
        whiteflyGroup.style.paddingLeft = "";
        hint.textContent = "Note: For Grape, Esca is a trunk-disease complex and 'Leaf Blight' preserves the GVLiD dataset label.";
      } else if (cropSelect.value === "Rice") {
        whiteflyGroup.style.borderLeft = "";
        whiteflyGroup.style.paddingLeft = "";
        hint.textContent = "Note: Rice Hispa is an insect pest (not a disease category) — record it here if observed.";
      } else {
        whiteflyGroup.style.borderLeft = "";
        whiteflyGroup.style.paddingLeft = "";
        hint.textContent = "Optional pest observation field.";
      }
    }
    cropSelect.addEventListener("change", updateCropHint);
    updateCropHint();

    // Auto-calculate crop age from sowing date for confirmation
    sowingInput.addEventListener("change", () => {
      if (!sowingInput.value) return;
      const sown = new Date(`${sowingInput.value}T00:00:00`);
      const now = new Date();
      const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
      const diffDays = Math.floor((today - sown) / (1000 * 60 * 60 * 24));
      if (diffDays >= 0) {
        ageInput.value = String(diffDays);
      }
    });

    // Optional Browser Geolocation (does NOT auto-determine soil type)
    geoBtn.addEventListener("click", () => {
      clearAlert("report-alert");
      if (!navigator.geolocation) {
        showAlert("report-alert", "Browser geolocation is unavailable. Please enter latitude and longitude manually.", "warning");
        return;
      }
      geoBtn.disabled = true;
      geoBtn.textContent = "Locating...";
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          document.getElementById("latitude").value = pos.coords.latitude.toFixed(6);
          document.getElementById("longitude").value = pos.coords.longitude.toFixed(6);
          showAlert("report-alert", "GPS coordinates filled. Please enter your soil type manually if known.", "info");
          geoBtn.disabled = false;
          geoBtn.textContent = "Use Browser GPS";
        },
        (err) => {
          showAlert("report-alert", `Could not obtain GPS location (${err.message}). Please enter coordinates manually.`, "warning");
          geoBtn.disabled = false;
          geoBtn.textContent = "Use Browser GPS";
        },
        { timeout: 10000 }
      );
    });

    function renderSelectedPreviews() {
      previewGrid.innerHTML = "";
      selectedFiles.forEach((entry, idx) => {
        const card = document.createElement("div");
        card.className = "img-preview-box";
        card.style.marginTop = "0";
        card.style.maxWidth = "180px";
        card.innerHTML = `
          <img src="${entry.url}" alt="Selected photo ${idx + 1}" style="max-height:110px;width:100%;object-fit:cover;" />
          <div class="form-hint" style="margin-top:0.3rem;word-break:break-all;">${escapeHtml(entry.file.name)} (${escapeHtml(formatBytes(entry.file.size))})</div>
          <button type="button" class="btn btn-secondary btn-sm" style="margin-top:0.35rem;width:100%;" data-remove-idx="${idx}">Remove</button>
        `;
        card.querySelector("[data-remove-idx]").addEventListener("click", () => {
          URL.revokeObjectURL(entry.url);
          selectedFiles.splice(idx, 1);
          renderSelectedPreviews();
        });
        previewGrid.appendChild(card);
      });
    }

    imagesInput.addEventListener("change", () => {
      const files = Array.from(imagesInput.files || []);
      imagesInput.value = "";
      if (!files.length) return;
      clearAlert("report-alert");

      for (const file of files) {
        if (selectedFiles.length >= MAX_FILES) {
          showAlert("report-alert", `Maximum ${MAX_FILES} photos allowed per crop report.`, "warning");
          break;
        }
        const err = validateUploadFile(file, "image");
        if (err) {
          showAlert("report-alert", `${file.name}: ${err}`);
          continue;
        }
        selectedFiles.push({ file, url: URL.createObjectURL(file) });
      }
      renderSelectedPreviews();
    });

    // Optional repeatable Pre-Sowing Fertilizer entries
    const fertListEl = document.getElementById("fertilizers-list");
    const addFertBtn = document.getElementById("add-fertilizer-btn");
    function addFertilizerRow() {
      if (!fertListEl) return;
      const row = document.createElement("div");
      row.className = "fert-entry";
      row.style.cssText =
        "border:1px solid var(--border);border-radius:var(--radius-sm);padding:0.75rem;margin-bottom:0.6rem;background:#fafcfb;";
      row.innerHTML = `
        <div class="form-grid">
          <div class="form-group">
            <label>Fertilizer Name / Type</label>
            <input type="text" class="fert-name" list="fertilizer-presets" maxlength="150" placeholder="e.g., Urea, DAP, FYM, Compost" />
          </div>
          <div class="form-group">
            <label>Category (optional)</label>
            <select class="fert-category">
              <option value="">Not sure</option>
              <option value="CHEMICAL">Chemical / inorganic</option>
              <option value="ORGANIC">Organic</option>
              <option value="BIOFERTILIZER">Biofertilizer</option>
              <option value="SOIL_AMENDMENT">Soil amendment</option>
              <option value="OTHER">Other</option>
              <option value="NOT_SURE">I don't know</option>
            </select>
          </div>
          <div class="form-group">
            <label>Quantity (optional)</label>
            <input type="number" class="fert-qty" min="0" step="any" placeholder="e.g., 50" />
          </div>
          <div class="form-group">
            <label>Unit (optional)</label>
            <select class="fert-unit">
              <option value="">Not sure</option>
              <option value="kg">kg</option>
              <option value="grams">grams</option>
              <option value="litres">litres</option>
              <option value="other">Other</option>
              <option value="not_sure">I don't know</option>
            </select>
          </div>
          <div class="form-group">
            <label>Composition N / P / K % (optional)</label>
            <div style="display:flex;gap:0.35rem;">
              <input type="number" class="fert-n" min="0" max="100" step="any" placeholder="N%" />
              <input type="number" class="fert-p" min="0" max="100" step="any" placeholder="P%" />
              <input type="number" class="fert-k" min="0" max="100" step="any" placeholder="K%" />
            </div>
          </div>
          <div class="form-group">
            <label>Other Nutrients (optional)</label>
            <input type="text" class="fert-other" maxlength="255" placeholder="e.g., Zinc, Sulphur, or leave blank" />
          </div>
          <div class="form-group">
            <label>Application Date (optional)</label>
            <input type="date" class="fert-date" />
          </div>
          <div class="form-group">
            <label>Approx. Timing Before Sowing (optional)</label>
            <input type="text" class="fert-timing" maxlength="120" placeholder="e.g., 7 days before sowing" />
          </div>
          <div class="form-group">
            <label>Application Method (optional)</label>
            <select class="fert-method">
              <option value="">Not sure</option>
              <option value="BROADCASTING">Broadcasting</option>
              <option value="PLACEMENT_NEAR_SEEDS">Placement near seeds</option>
              <option value="SOIL_INCORPORATION">Soil incorporation</option>
              <option value="OTHER">Other</option>
              <option value="NOT_SURE">I don't know</option>
            </select>
          </div>
          <div class="form-group" style="display:flex;align-items:flex-end;">
            <button type="button" class="btn btn-secondary btn-sm fert-remove-btn">Remove Entry</button>
          </div>
        </div>
      `;
      row.querySelector(".fert-remove-btn").addEventListener("click", () => row.remove());
      fertListEl.appendChild(row);
    }
    if (addFertBtn) addFertBtn.addEventListener("click", addFertilizerRow);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert("report-alert");

      const latRaw = document.getElementById("latitude").value.trim();
      const lonRaw = document.getElementById("longitude").value.trim();
      if ((latRaw && !lonRaw) || (!latRaw && lonRaw)) {
        showAlert("report-alert", "Please enter both latitude and longitude together, or leave both blank.");
        return;
      }

      const fd = new FormData();
      fd.append("crop_name", cropSelect.value);
      fd.append("growth_stage", document.getElementById("growth_stage").value.trim());
      fd.append("symptom_description", document.getElementById("symptom_description").value.trim());
      fd.append("crop_age_confirmed", document.getElementById("crop_age_confirmed").checked ? "true" : "false");

      const optionalFields = [
        "crop_variety",
        "sowing_date",
        "crop_age_days",
        "soil_type",
        "soil_ph",
        "soil_ph_source",
        "soil_test_date",
        "latitude",
        "longitude",
        "location_label",
        "district",
        "state",
        "symptoms_first_noticed",
        "pest_observations",
        "whitefly_observed",
        "additional_observations",
      ];
      const phRaw = document.getElementById("soil_ph")?.value.trim() || "";
      if (phRaw !== "") {
        const phVal = Number(phRaw);
        if (Number.isNaN(phVal) || phVal < 0 || phVal > 14) {
          showAlert("report-alert", "Soil pH must be a number between 0 and 14.");
          return;
        }
      }
      optionalFields.forEach((id) => {
        const el = document.getElementById(id);
        const val = el ? el.value.trim() : "";
        if (val !== "") fd.append(id, val);
      });

      const fertRows = fertListEl ? Array.from(fertListEl.querySelectorAll(".fert-entry")) : [];
      const fertilizersPayload = [];
      for (const row of fertRows) {
        const name = row.querySelector(".fert-name").value.trim();
        if (!name) continue;
        const qtyRaw = row.querySelector(".fert-qty").value.trim();
        if (qtyRaw !== "" && (Number.isNaN(Number(qtyRaw)) || Number(qtyRaw) < 0)) {
          showAlert("report-alert", `Invalid negative or non-numeric quantity for fertilizer "${name}".`);
          return;
        }
        const entry = { fertilizer_name: name };
        const cat = row.querySelector(".fert-category").value;
        const unit = row.querySelector(".fert-unit").value;
        const other = row.querySelector(".fert-other").value.trim();
        const dt = row.querySelector(".fert-date").value;
        const timing = row.querySelector(".fert-timing").value.trim();
        const method = row.querySelector(".fert-method").value;
        const nVal = row.querySelector(".fert-n").value.trim();
        const pVal = row.querySelector(".fert-p").value.trim();
        const kVal = row.querySelector(".fert-k").value.trim();
        if (cat) entry.fertilizer_category = cat;
        if (qtyRaw !== "") entry.quantity = Number(qtyRaw);
        if (unit) entry.quantity_unit = unit;
        if (nVal !== "") entry.nutrient_n_pct = Number(nVal);
        if (pVal !== "") entry.nutrient_p_pct = Number(pVal);
        if (kVal !== "") entry.nutrient_k_pct = Number(kVal);
        if (other) entry.other_nutrients = other;
        if (dt) entry.application_date = dt;
        if (timing) entry.application_timing = timing;
        if (method) entry.application_method = method;
        fertilizersPayload.push(entry);
      }
      if (fertilizersPayload.length) {
        fd.append("fertilizers_json", JSON.stringify(fertilizersPayload));
      }
      selectedFiles.forEach((entry) => fd.append("images", entry.file));

      submitBtn.disabled = true;
      submitBtn.textContent = "Submitting report...";

      try {
        const created = await window.API.upload("/api/farmer/reports", fd);
        window.location.href = `farmer-reports.html?reportId=${created.id}&created=1`;
      } catch (err) {
        showAlert("report-alert", err.message || "Failed to submit crop report.");
        submitBtn.disabled = false;
        submitBtn.textContent = "Submit Crop Report";
      }
    });
  }

  async function initReports() {
    const user = await window.Auth.requireAuth(["FARMER"]);
    if (!user) return;

    const listEl = document.getElementById("reports-list");
    const detailEl = document.getElementById("report-detail");
    const createdFlag = getQueryParam("created");
    const initialId = Number(getQueryParam("reportId")) || null;
    let activeImgUrl = null;

    if (createdFlag === "1") {
      showAlert("reports-alert", "Crop report submitted successfully. You can now run a weather-based environmental risk assessment or open a specialist consultation.", "success");
    }

    async function loadReportDetail(reportId) {
      if (activeImgUrl) {
        URL.revokeObjectURL(activeImgUrl);
        activeImgUrl = null;
      }
      setLoadingHtml(detailEl, `Loading report #${reportId}...`);
      try {
        const [report, assessData, farmerCases, aiAnalyses, aiMode] = await Promise.all([
          window.API.get(`/api/farmer/reports/${reportId}`),
          window.API.get(`/api/farmer/reports/${reportId}/assessments`),
          window.API.get("/api/farmer/cases"),
          window.API.get(`/api/farmer/reports/${reportId}/ai-analyses`).catch(() => []),
          window.API.get("/api/ai-mode").catch(() => null),
        ]);
        const isDevMode = Boolean(aiMode && aiMode.active_mode === "CNN_YOLO_DEVELOPMENT");

        const linkedCase = farmerCases.find((c) => c.crop_report_id === report.id);

        detailEl.innerHTML = `
          <div class="card">
            <div class="card-header">
              <div>
                <h2>Report #${report.id} — ${escapeHtml(report.crop_name)}</h2>
                <div class="form-hint">Submitted ${escapeHtml(formatDateTime(report.created_at))}</div>
              </div>
              <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">
                <button type="button" class="btn btn-primary btn-sm" id="run-risk-btn">Run Risk Assessment</button>
                <button type="button" class="btn btn-secondary btn-sm" id="refresh-weather-btn">Refresh Weather &amp; Re-assess</button>
                ${
                  linkedCase
                    ? `<a href="farmer-consultations.html?caseId=${linkedCase.id}" class="btn btn-secondary btn-sm">Open Case #${linkedCase.id} (${escapeHtml(humanStatus(linkedCase.status))})</a>`
                    : `<button type="button" class="btn btn-secondary btn-sm" id="create-case-btn">Request Specialist Consultation</button>`
                }
              </div>
            </div>
            <div class="card-body">
              <div id="detail-action-alert"></div>
              <div class="kv-grid">
                <div class="kv-item"><div class="kv-label">Crop / Variety</div><div class="kv-value">${escapeHtml(report.crop_name)}${report.crop_variety ? ` (${escapeHtml(report.crop_variety)})` : ""}</div></div>
                <div class="kv-item"><div class="kv-label">Growth Stage</div><div class="kv-value">${escapeHtml(report.growth_stage)}</div></div>
                <div class="kv-item"><div class="kv-label">Sowing Date / Age</div><div class="kv-value">${escapeHtml(report.sowing_date || "—")} ${report.crop_age_days != null ? `(${report.crop_age_days} days${report.crop_age_confirmed ? ", confirmed" : ""})` : ""}</div></div>
                <div class="kv-item"><div class="kv-label">Soil Type</div><div class="kv-value">${escapeHtml(report.soil_type || "Not specified")}</div></div>
                <div class="kv-item"><div class="kv-label">Location</div><div class="kv-value">${escapeHtml([report.location_label, report.district, report.state].filter(Boolean).join(", ") || "Not specified")}</div></div>
                <div class="kv-item"><div class="kv-label">GPS Coordinates</div><div class="kv-value">${report.latitude != null ? `${report.latitude}, ${report.longitude}` : "Not provided"}</div></div>
                <div class="kv-item"><div class="kv-label">Symptoms First Noticed</div><div class="kv-value">${escapeHtml(report.symptoms_first_noticed || "Not specified")}</div></div>
                <div class="kv-item"><div class="kv-label">Whitefly Observed</div><div class="kv-value">${report.whitefly_observed === true ? "Yes" : report.whitefly_observed === false ? "No" : "Not reported"}</div></div>
              </div>
              <div style="margin-top:0.9rem;">
                <div class="kv-label">Farmer-Reported Symptoms</div>
                <p style="font-size:0.92rem;margin:0.2rem 0 0.7rem;">${escapeHtml(report.symptom_description)}</p>
                ${report.pest_observations ? `<div class="kv-label">Pest Observations</div><p style="font-size:0.9rem;margin:0.2rem 0 0.7rem;">${escapeHtml(report.pest_observations)}</p>` : ""}
                ${report.additional_observations ? `<div class="kv-label">Additional Observations</div><p style="font-size:0.9rem;margin:0.2rem 0 0;">${escapeHtml(report.additional_observations)}</p>` : ""}
              </div>
              ${renderSoilFertilizerSummary(report, { isSpecialist: false })}
              <div style="margin-top:1rem;">
                <div class="kv-label">Submitted Crop Evidence Photograph</div>
                <div id="evidence-img-slot" style="margin-top:0.4rem;">
                  ${report.image_evidence.has_image ? `<div class="loading-row"><span class="spinner"></span><span>Loading private image...</span></div>` : `<p class="form-hint" style="margin:0;">No crop image uploaded with this report.</p>`}
                </div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <h3>${isDevMode ? "Custom ML Model Status" : "AI Preliminary Image Analysis"}</h3>
                <div class="form-hint">${
                  isDevMode
                    ? "CNN / YOLO Development Mode — Custom models are not yet implemented"
                    : "AI PRELIMINARY ANALYSIS – NOT A CONFIRMED DIAGNOSIS &middot; Explicit user trigger only"
                }</div>
              </div>
              ${
                isDevMode
                  ? `<button type="button" class="btn btn-secondary btn-sm" id="analyze-image-btn" disabled title="Custom CNN/YOLO pipeline is under development">Unavailable — Under Development</button>`
                  : `<button type="button" class="btn btn-primary btn-sm" id="analyze-image-btn" ${report.image_evidence.has_image ? "" : "disabled"}>Analyze Crop Image</button>`
              }
            </div>
            <div class="card-body">
              ${renderAiModeBanner(aiMode, { role: "FARMER" })}
              <div id="ai-action-alert"></div>
              <div id="ai-analysis-history">
                ${
                  Array.isArray(aiAnalyses) && aiAnalyses.length
                    ? `<div class="kv-label" style="margin-bottom:0.45rem;">${isDevMode ? "Historical Gemini Analyses (Preserved)" : "Analysis History"}</div>${aiAnalyses.map(renderAiAnalysisBlock).join("")}`
                    : isDevMode
                    ? `<div class="empty-state">No historical Gemini analyses exist for this report. Custom CNN/YOLO inference is not implemented yet.</div>`
                    : `<div class="empty-state">${
                        report.image_evidence.has_image
                          ? 'No AI analysis run yet. Click <strong>Analyze Crop Image</strong> to request a preliminary Gemini observation.'
                          : "Upload a crop photograph with a report to use preliminary AI image analysis."
                      }</div>`
                }
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-header"><h3>Weather Observations (Open-Meteo)</h3></div>
            <div class="card-body">${renderWeatherSummary(assessData.weather_observations)}</div>
          </div>

          <div class="card">
            <div class="card-header">
              <h3>Environmental Risk Assessments</h3>
              <span class="form-hint">Rule-based · Independent of AI</span>
            </div>
            <div class="card-body">
              <div class="alert alert-warning" style="font-size:0.83rem;">
                ${escapeHtml(assessData.disclaimer || "Environmental risk categories reflect weather suitability only — not confirmed disease diagnosis or calibrated probabilities.")}
              </div>
              ${
                assessData.environmental_risk_assessments && assessData.environmental_risk_assessments.length
                  ? assessData.environmental_risk_assessments.map(renderEvidenceRiskBlock).join("")
                  : `<div class="empty-state">No risk assessments stored yet. Click <strong>Run Risk Assessment</strong> above.</div>`
              }
            </div>
          </div>
        `;

        // Fetch all authenticated crop images via Bearer token
        const imgSlot = document.getElementById("evidence-img-slot");
        const reportImages = Array.isArray(report.images) && report.images.length
          ? report.images
          : report.image_evidence.has_image && report.image_evidence.download_endpoint
          ? [{ id: 0, original_filename: report.image_evidence.original_filename, size_bytes: report.image_evidence.size_bytes, download_endpoint: report.image_evidence.download_endpoint }]
          : [];
        if (reportImages.length && imgSlot) {
          imgSlot.innerHTML = `<div style="display:flex;gap:0.75rem;flex-wrap:wrap;" id="evidence-gallery"></div>`;
          const gallery = document.getElementById("evidence-gallery");
          for (const imgMeta of reportImages) {
            try {
              const blobRes = await window.API.getBlob(imgMeta.download_endpoint);
              const box = document.createElement("div");
              box.className = "img-preview-box";
              box.style.marginTop = "0";
              box.style.maxWidth = "260px";
              box.innerHTML = `
                <img src="${blobRes.blobUrl}" alt="${escapeHtml(imgMeta.original_filename || "Crop evidence")}" style="max-height:190px;width:100%;object-fit:cover;" />
                <div class="form-hint" style="margin-top:0.35rem;">${escapeHtml(imgMeta.original_filename || "photo")} (${escapeHtml(formatBytes(imgMeta.size_bytes))})</div>
              `;
              gallery.appendChild(box);
            } catch (imgErr) {
              const errDiv = document.createElement("div");
              errDiv.className = "alert alert-error";
              errDiv.textContent = imgErr.message || "Could not load photo.";
              gallery.appendChild(errDiv);
            }
          }
        }

        async function runAssess(refreshWeather) {
          const btnId = refreshWeather ? "refresh-weather-btn" : "run-risk-btn";
          const btn = document.getElementById(btnId);
          btn.disabled = true;
          btn.textContent = "Assessing...";
          clearAlert("detail-action-alert");
          try {
            await window.API.post(`/api/farmer/reports/${report.id}/assess-risk?refresh_weather=${refreshWeather}`, {});
            await loadReportDetail(report.id);
            showAlert("detail-action-alert", "Environmental risk assessment completed and saved.", "success");
          } catch (err) {
            showAlert("detail-action-alert", err.message || "Risk assessment failed.");
            btn.disabled = false;
            btn.textContent = refreshWeather ? "Refresh Weather & Re-assess" : "Run Risk Assessment";
          }
        }

        document.getElementById("run-risk-btn").addEventListener("click", () => runAssess(false));
        document.getElementById("refresh-weather-btn").addEventListener("click", () => runAssess(true));

        const analyzeBtn = document.getElementById("analyze-image-btn");
        if (analyzeBtn && !isDevMode && report.image_evidence.has_image) {
          analyzeBtn.addEventListener("click", async () => {
            analyzeBtn.disabled = true;
            analyzeBtn.textContent = "Analyzing image...";
            clearAlert("ai-action-alert");
            try {
              await window.API.post(`/api/farmer/reports/${report.id}/ai-analysis`, {});
              await loadReportDetail(report.id);
              showAlert("ai-action-alert", "Preliminary AI analysis saved below. This is NOT a confirmed diagnosis.", "info");
            } catch (err) {
              showAlert("ai-action-alert", err.message || "AI crop image analysis failed.");
              analyzeBtn.disabled = false;
              analyzeBtn.textContent = "Analyze Crop Image";
            }
          });
        }

        const createCaseBtn = document.getElementById("create-case-btn");
        if (createCaseBtn) {
          createCaseBtn.addEventListener("click", async () => {
            createCaseBtn.disabled = true;
            createCaseBtn.textContent = "Creating case...";
            clearAlert("detail-action-alert");
            try {
              const newCase = await window.API.post("/api/farmer/cases", {
                crop_report_id: report.id,
                priority: "NORMAL",
              });
              window.location.href = `farmer-consultations.html?caseId=${newCase.id}&created=1`;
            } catch (err) {
              showAlert("detail-action-alert", err.message || "Could not create consultation case.");
              createCaseBtn.disabled = false;
              createCaseBtn.textContent = "Request Specialist Consultation";
            }
          });
        }
      } catch (err) {
        detailEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message || "Unable to load report details.")}</div>`;
      }
    }

    setLoadingHtml(listEl, "Loading your reports...");
    try {
      const reports = await window.API.get("/api/farmer/reports");
      if (!reports.length) {
        listEl.innerHTML = `<div class="empty-state">You have not submitted any crop reports yet. <a href="farmer-report-create.html">Submit a report</a>.</div>`;
        detailEl.innerHTML = "";
        return;
      }

      listEl.innerHTML = `
        <div class="table-wrap"><table>
          <thead><tr><th>ID</th><th>Crop</th><th>Stage</th><th>Location</th><th>Photo</th><th>Submitted</th><th></th></tr></thead>
          <tbody>
            ${reports
              .map(
                (r) => `<tr>
                  <td>#${r.id}</td>
                  <td><strong>${escapeHtml(r.crop_name)}</strong></td>
                  <td>${escapeHtml(r.growth_stage)}</td>
                  <td>${escapeHtml([r.district, r.state].filter(Boolean).join(", ") || r.location_label || "—")}</td>
                  <td>${r.image_evidence.has_image ? renderBadge("Attached", "badge-green") : renderBadge("None", "badge-neutral")}</td>
                  <td>${escapeHtml(formatDate(r.created_at))}</td>
                  <td><button type="button" class="btn btn-secondary btn-sm" data-view-report="${r.id}">Open</button></td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table></div>
      `;

      listEl.querySelectorAll("[data-view-report]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const rid = Number(btn.dataset.viewReport);
          window.history.replaceState(null, "", `?reportId=${rid}`);
          loadReportDetail(rid);
        });
      });

      const targetId = initialId && reports.some((r) => r.id === initialId) ? initialId : reports[0].id;
      loadReportDetail(targetId);
    } catch (err) {
      showAlert("reports-alert", err.message || "Failed to load crop reports.");
      listEl.innerHTML = "";
    }
  }

  async function initConsultations() {
    const user = await window.Auth.requireAuth(["FARMER"]);
    if (!user) return;

    const listEl = document.getElementById("cases-list");
    const detailEl = document.getElementById("case-detail");
    const initialId = Number(getQueryParam("caseId")) || null;

    if (getQueryParam("created") === "1") {
      showAlert("consult-alert", "Consultation case created and queued for verified agricultural specialists.", "success");
    }

    async function loadCaseDetail(caseId) {
      setLoadingHtml(detailEl, `Loading consultation #${caseId}...`);
      try {
        const [c, msgPage] = await Promise.all([
          window.API.get(`/api/farmer/cases/${caseId}`),
          window.API.get(`/api/farmer/cases/${caseId}/messages?limit=100&offset=0`),
        ]);

        const specialistHtml = c.assigned_specialist
          ? `<div class="kv-grid">
               <div class="kv-item"><div class="kv-label">Name</div><div class="kv-value">${escapeHtml(c.assigned_specialist.full_name)}</div></div>
               <div class="kv-item"><div class="kv-label">Qualification</div><div class="kv-value">${escapeHtml(c.assigned_specialist.qualification)}</div></div>
               <div class="kv-item"><div class="kv-label">Institution</div><div class="kv-value">${escapeHtml(c.assigned_specialist.institution_name)}</div></div>
               <div class="kv-item"><div class="kv-label">Specialisation</div><div class="kv-value">${escapeHtml(c.assigned_specialist.specialisation)} (${c.assigned_specialist.years_of_experience} yrs)</div></div>
             </div>`
          : `<p class="form-hint" style="margin:0;">Waiting for an administrator-verified specialist to accept this case.</p>`;

        const responsesHtml =
          c.specialist_responses && c.specialist_responses.length
            ? c.specialist_responses
                .map(
                  (r) => `<div class="response-item">
                    <div style="display:flex;justify-content:space-between;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.45rem;">
                      ${renderBadge("Verified Specialist Assessment", "badge-green")}
                      <span class="form-hint">${escapeHtml(formatDateTime(r.created_at))}</span>
                    </div>
                    <p style="margin:0 0 0.4rem;"><strong>Observations:</strong> ${escapeHtml(r.observations)}</p>
                    ${r.preliminary_assessment ? `<p style="margin:0 0 0.4rem;"><strong>Preliminary Assessment:</strong> ${escapeHtml(r.preliminary_assessment)}</p>` : ""}
                    <p style="margin:0 0 0.4rem;"><strong>Recommendations:</strong> ${escapeHtml(r.recommendations)}</p>
                    ${r.additional_info_requested ? `<div class="alert alert-warning" style="margin:0.4rem 0;font-size:0.86rem;"><strong>Additional Information Requested:</strong> ${escapeHtml(r.additional_info_requested)}</div>` : ""}
                    ${r.follow_up_instructions ? `<p style="margin:0;"><strong>Follow-Up Instructions:</strong> ${escapeHtml(r.follow_up_instructions)}</p>` : ""}
                  </div>`
                )
                .join("")
            : `<div class="empty-state">No specialist responses yet.</div>`;

        const messagesHtml =
          msgPage.messages && msgPage.messages.length
            ? msgPage.messages
                .map(
                  (m) => `<div class="msg-bubble ${m.sender_id === user.id ? "msg-mine" : "msg-other"}">
                    <div class="msg-meta"><strong>${escapeHtml(m.sender_name)}</strong> <span>${escapeHtml(m.sender_role)}</span> <span>${escapeHtml(formatDateTime(m.created_at))}</span></div>
                    <div>${escapeHtml(m.message_text)}</div>
                    ${m.attachment ? `<div class="msg-att-slot" data-att-url="${escapeHtml(m.attachment.download_endpoint)}" data-att-name="${escapeHtml(m.attachment.original_filename)}" style="margin-top:0.45rem;"><span class="form-hint">Loading attached photo...</span></div>` : ""}
                  </div>`
                )
                .join("")
            : `<div class="empty-state" style="padding:1rem;">No messages yet.</div>`;

        const canSend = !["CLOSED", "CANCELLED"].includes(c.status);
        const canCancel = c.status === "OPEN";

        detailEl.innerHTML = `
          <div class="card">
            <div class="card-header">
              <div>
                <h2>Case #${c.id} — ${escapeHtml(c.crop_report.crop_name)} (Report #${c.crop_report_id})</h2>
                <div class="form-hint">Created ${escapeHtml(formatDateTime(c.created_at))}</div>
              </div>
              <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;">
                ${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}
                ${renderBadge(`Priority: ${c.priority}`, "badge-neutral")}
                <a class="btn btn-secondary btn-sm" href="farmer-reports.html?reportId=${c.crop_report_id}">View Full Report</a>
                ${canCancel ? `<button type="button" class="btn btn-danger btn-sm" id="cancel-case-btn">Cancel Case</button>` : ""}
              </div>
            </div>
            <div class="card-body">
              <div id="case-action-alert"></div>
              <h3 style="font-size:0.95rem;margin-bottom:0.5rem;">Assigned Specialist</h3>
              ${specialistHtml}
            </div>
          </div>

          <div class="card">
            <div class="card-header"><h3>Specialist Responses (${c.specialist_responses.length})</h3></div>
            <div class="card-body">${responsesHtml}</div>
          </div>

          <div class="card">
            <div class="card-header"><h3>Case Messages (${msgPage.total})</h3></div>
            <div class="card-body">
              <div class="message-thread" id="msg-thread">${messagesHtml}</div>
              ${
                canSend
                  ? `<form id="farmer-msg-form" style="margin-top:0.85rem;">
                       <div class="form-group">
                         <label for="farmer-msg-input">Send a follow-up message</label>
                         <textarea id="farmer-msg-input" maxlength="2000" required placeholder="Share follow-up observations or reply to the specialist..."></textarea>
                       </div>
                       <div class="form-group">
                         <label for="farmer-msg-image">Attach Crop Photograph (optional follow-up photo)</label>
                         <input type="file" id="farmer-msg-image" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" />
                         <div class="form-hint">JPG, JPEG, PNG, or WEBP (max 5 MB).</div>
                       </div>
                       <button type="submit" class="btn btn-primary btn-sm" id="farmer-msg-btn">Send Message</button>
                     </form>`
                  : `<p class="form-hint" style="margin:0.75rem 0 0;">Messaging is closed because this case is ${escapeHtml(humanStatus(c.status))}.</p>`
              }
            </div>
          </div>
        `;

        const cancelBtn = document.getElementById("cancel-case-btn");
        if (cancelBtn) {
          cancelBtn.addEventListener("click", async () => {
            if (!window.confirm("Cancel this open consultation case?")) return;
            cancelBtn.disabled = true;
            try {
              await window.API.post(`/api/farmer/cases/${c.id}/cancel`, {});
              await loadCasesList(c.id);
              showAlert("case-action-alert", "Consultation case cancelled.", "info");
            } catch (err) {
              showAlert("case-action-alert", err.message || "Could not cancel case.");
              cancelBtn.disabled = false;
            }
          });
        }

        // Hydrate authenticated message image attachments
        detailEl.querySelectorAll(".msg-att-slot").forEach(async (slot) => {
          try {
            const res = await window.API.getBlob(slot.dataset.attUrl);
            slot.innerHTML = `<img src="${res.blobUrl}" alt="${escapeHtml(slot.dataset.attName)}" style="max-height:180px;border-radius:6px;border:1px solid var(--border);" />`;
          } catch (_e) {
            slot.innerHTML = `<span class="form-hint">Unable to load attached photo.</span>`;
          }
        });

        const msgForm = document.getElementById("farmer-msg-form");
        if (msgForm) {
          msgForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const text = document.getElementById("farmer-msg-input").value.trim();
            const imgInput = document.getElementById("farmer-msg-image");
            const file = imgInput ? imgInput.files[0] : null;
            if (!text) {
              showAlert("case-action-alert", "Message cannot be empty.");
              return;
            }
            if (file) {
              const fileErr = validateUploadFile(file, "image");
              if (fileErr) {
                showAlert("case-action-alert", fileErr);
                return;
              }
            }
            const btn = document.getElementById("farmer-msg-btn");
            btn.disabled = true;
            try {
              if (file) {
                const fd = new FormData();
                fd.append("message_text", text);
                fd.append("image", file);
                await window.API.upload(`/api/farmer/cases/${c.id}/messages/with-image`, fd);
              } else {
                await window.API.post(`/api/farmer/cases/${c.id}/messages`, { message_text: text });
              }
              await loadCasesList(c.id);
            } catch (err) {
              showAlert("case-action-alert", err.message || "Failed to send message.");
              btn.disabled = false;
            }
          });
        }
      } catch (err) {
        detailEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message || "Unable to load case details.")}</div>`;
      }
    }

    async function loadCasesList(selectId) {
      setLoadingHtml(listEl, "Loading consultations...");
      try {
        const cases = await window.API.get("/api/farmer/cases");
        if (!cases.length) {
          listEl.innerHTML = `<div class="empty-state">No consultation cases yet. <a href="farmer-reports.html">Open a report</a> to request specialist review.</div>`;
          detailEl.innerHTML = "";
          return;
        }
        listEl.innerHTML = `
          <div class="table-wrap"><table>
            <thead><tr><th>Case</th><th>Report</th><th>Crop</th><th>Status</th><th>Priority</th><th>Updated</th><th></th></tr></thead>
            <tbody>
              ${cases
                .map(
                  (c) => `<tr>
                    <td>#${c.id}</td>
                    <td>#${c.crop_report_id}</td>
                    <td><strong>${escapeHtml(c.crop_name)}</strong></td>
                    <td>${renderBadge(humanStatus(c.status), statusBadgeClass(c.status))}</td>
                    <td>${escapeHtml(c.priority)}</td>
                    <td>${escapeHtml(formatDateTime(c.updated_at))}</td>
                    <td><button type="button" class="btn btn-secondary btn-sm" data-open-case="${c.id}">View</button></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table></div>
        `;
        listEl.querySelectorAll("[data-open-case]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const cid = Number(btn.dataset.openCase);
            window.history.replaceState(null, "", `?caseId=${cid}`);
            loadCaseDetail(cid);
          });
        });

        const targetId = selectId && cases.some((c) => c.id === selectId) ? selectId : cases[0].id;
        loadCaseDetail(targetId);
      } catch (err) {
        showAlert("consult-alert", err.message || "Failed to load consultation cases.");
        listEl.innerHTML = "";
      }
    }

    await loadCasesList(initialId);
  }

  return { initDashboard, initReportCreate, initReports, initConsultations };
})();
