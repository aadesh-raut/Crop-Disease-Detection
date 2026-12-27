/* Shared Safe Rendering & Formatting Utilities */
(function () {
  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  }

  function formatDateTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function formatBytes(bytes) {
    if (!bytes && bytes !== 0) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function getQueryParam(name) {
    return new URLSearchParams(window.location.search).get(name);
  }

  function statusBadgeClass(status) {
    const s = String(status || "").toUpperCase();
    if (["APPROVED", "RESOLVED", "OK", "ESTABLISHED", "LOW"].includes(s)) return "badge-green";
    if (["ELEVATED", "REJECTED", "SUSPENDED", "ERROR", "TIMEOUT", "CANCELLED"].includes(s)) return "badge-red";
    if (
      [
        "PENDING",
        "UNDER_REVIEW",
        "WAITING_FOR_FARMER",
        "MORE_INFORMATION_REQUIRED",
        "MODERATE",
        "PROVISIONAL",
        "PARTIAL",
      ].includes(s)
    ) {
      return "badge-amber";
    }
    if (["OPEN", "ACCEPTED", "RESPONDED", "AI_REVIEWED"].includes(s)) return "badge-blue";
    return "badge-neutral";
  }

  function riskBadgeClass(category) {
    const c = String(category || "").toLowerCase();
    if (c === "low") return "badge-green";
    if (c === "moderate") return "badge-amber";
    if (c === "elevated") return "badge-red";
    return "badge-neutral";
  }

  function renderBadge(label, cls) {
    return `<span class="badge ${escapeHtml(cls)}">${escapeHtml(label)}</span>`;
  }

  function showAlert(containerId, message, type = "error") {
    const el = typeof containerId === "string" ? document.getElementById(containerId) : containerId;
    if (!el) return;
    const typeClass =
      type === "success"
        ? "alert-success"
        : type === "warning"
        ? "alert-warning"
        : type === "info"
        ? "alert-info"
        : "alert-error";
    el.innerHTML = `<div class="alert ${typeClass}" role="alert">${escapeHtml(message)}</div>`;
    el.classList.remove("hidden");
  }

  function clearAlert(containerId) {
    const el = typeof containerId === "string" ? document.getElementById(containerId) : containerId;
    if (!el) return;
    el.innerHTML = "";
  }

  function setLoadingHtml(container, text = "Loading...") {
    if (!container) return;
    container.innerHTML = `<div class="loading-row"><span class="spinner"></span><span>${escapeHtml(text)}</span></div>`;
  }

  function validateUploadFile(file, kind = "image") {
    if (!file) return null;
    const cfg = window.APP_CONFIG;
    const maxBytes = cfg.MAX_UPLOAD_SIZE_MB * 1024 * 1024;
    if (file.size === 0) {
      return "The selected file is empty.";
    }
    if (file.size > maxBytes) {
      return `File exceeds the maximum allowed size of ${cfg.MAX_UPLOAD_SIZE_MB} MB.`;
    }
    const lowerName = (file.name || "").toLowerCase();
    const extList = kind === "document" ? cfg.ALLOWED_DOC_EXTENSIONS : cfg.ALLOWED_IMAGE_EXTENSIONS;
    const mimeList = kind === "document" ? cfg.ALLOWED_DOC_TYPES : cfg.ALLOWED_IMAGE_TYPES;
    const validExt = extList.some((ext) => lowerName.endsWith(ext));
    if (!validExt) {
      return `Unsupported file extension. Allowed: ${extList.join(", ").toUpperCase()}.`;
    }
    if (file.type && !mimeList.includes(file.type.toLowerCase())) {
      return `Unsupported file type '${file.type}'.`;
    }
    return null;
  }

  function humanStatus(status) {
    if (!status) return "—";
    return String(status).replace(/_/g, " ");
  }

  function renderEvidenceRiskBlock(item) {
    const listHtml = (arr) =>
      arr && arr.length
        ? `<ul class="evidence-list">${arr.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`
        : `<p class="form-hint" style="margin:0.2rem 0 0.5rem;">None recorded.</p>`;

    const summary = item.evidence_classification_summary || {};
    const tierTags = ["ESTABLISHED", "PROVISIONAL", "UNSUPPORTED"]
      .filter((t) => Array.isArray(summary[t]) && summary[t].length)
      .map((t) => `${renderBadge(`${t}: ${summary[t].length}`, statusBadgeClass(t))}`)
      .join(" ");

    return `
      <div class="risk-block">
        <div class="risk-block-header">
          <div>
            <h4 style="margin:0;">${escapeHtml(item.disease_name)}</h4>
            <div class="risk-pathogen">${escapeHtml(item.pathogen_scientific_name || "Pathogen not recorded")}</div>
          </div>
          <div style="display:flex;gap:0.4rem;align-items:center;flex-wrap:wrap;">
            ${renderBadge(item.environmental_risk_category || "Insufficient Data", riskBadgeClass(item.environmental_risk_category))}
            ${item.threshold_status ? renderBadge(item.threshold_status, "badge-neutral") : ""}
          </div>
        </div>
        <p style="font-size:0.9rem;margin-bottom:0.5rem;">${escapeHtml(item.explanation)}</p>
        <div class="form-hint" style="margin-bottom:0.5rem;">
          Period assessed: <strong>${escapeHtml(item.weather_period_assessed || "Unavailable")}</strong>
          ${item.rules_version ? ` &middot; Rules: ${escapeHtml(item.rules_version)}` : ""}
        </div>
        ${tierTags ? `<div style="display:flex;gap:0.4rem;flex-wrap:wrap;margin-bottom:0.5rem;">${tierTags}</div>` : ""}
        <div class="evidence-tier-title">${renderBadge("ESTABLISHED", "badge-green")} Parameters</div>
        ${listHtml(item.established_factors)}
        <div class="evidence-tier-title">${renderBadge("PROVISIONAL", "badge-amber")} Parameters</div>
        ${listHtml(item.provisional_factors)}
        <div class="evidence-tier-title">${renderBadge("UNSUPPORTED", "badge-neutral")} Excluded (Zero Weight)</div>
        ${listHtml(item.unsupported_parameters)}
        ${
          item.conflicting_evidence_notes && item.conflicting_evidence_notes.length
            ? `<div class="evidence-tier-title">Source Disagreements / Regional Notes</div>${listHtml(item.conflicting_evidence_notes)}`
            : ""
        }
        <div class="evidence-tier-title">Missing / Unmeasured Information</div>
        ${listHtml(item.missing_information)}
        <div class="alert alert-info" style="margin:0.65rem 0 0;font-size:0.82rem;">
          <strong>Limitations:</strong> ${escapeHtml(item.limitations)}
        </div>
      </div>
    `;
  }

  function renderWeatherSummary(weather) {
    if (!weather) {
      return `<div class="alert alert-warning">No weather observations have been fetched yet for this report.</div>`;
    }
    const derived = weather.derived_indicators || {};
    const statusBadge = renderBadge(weather.data_status, statusBadgeClass(weather.data_status));
    return `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.75rem;">
        <div style="font-size:0.88rem;color:var(--text-muted);">
          Source: <strong>${escapeHtml(weather.source)}</strong> &middot;
          Period: <strong>${escapeHtml(weather.period_start || "—")} to ${escapeHtml(weather.period_end || "—")}</strong>
        </div>
        ${statusBadge}
      </div>
      ${weather.error_message ? `<div class="alert alert-warning" style="font-size:0.84rem;">${escapeHtml(weather.error_message)}</div>` : ""}
      <div class="kv-grid">
        <div class="kv-item"><div class="kv-label">Mean Temperature</div><div class="kv-value">${weather.temperature_c != null ? `${weather.temperature_c} °C` : "Unavailable"}</div></div>
        <div class="kv-item"><div class="kv-label">Min / Max Temperature</div><div class="kv-value">${weather.temp_min_c != null ? `${weather.temp_min_c} °C` : "—"} / ${weather.temp_max_c != null ? `${weather.temp_max_c} °C` : "—"}</div></div>
        <div class="kv-item"><div class="kv-label">Mean Relative Humidity</div><div class="kv-value">${weather.relative_humidity_pct != null ? `${weather.relative_humidity_pct}%` : "Unavailable"}</div></div>
        <div class="kv-item"><div class="kv-label">Total Precipitation</div><div class="kv-value">${weather.precipitation_mm != null ? `${weather.precipitation_mm} mm` : "Unavailable"}</div></div>
        <div class="kv-item"><div class="kv-label">Max Wind Speed</div><div class="kv-value">${weather.wind_speed_kmh != null ? `${weather.wind_speed_kmh} km/h` : "Unavailable"}</div></div>
        <div class="kv-item"><div class="kv-label">Leaf Wetness Duration</div><div class="kv-value">${weather.leaf_wetness_hours != null ? `${weather.leaf_wetness_hours} h` : "Not measured by Open-Meteo"}</div></div>
        <div class="kv-item"><div class="kv-label">Max Consec. Hours RH ≥ 90% (Proxy)</div><div class="kv-value">${derived.max_consecutive_hours_rh_gte_90_pct != null ? `${derived.max_consecutive_hours_rh_gte_90_pct} h` : "Unavailable"}</div></div>
        <div class="kv-item"><div class="kv-label">Max Consec. Dry Days (&lt;1 mm)</div><div class="kv-value">${derived.max_consecutive_dry_days != null ? `${derived.max_consecutive_dry_days} days` : "Unavailable"}</div></div>
      </div>
      ${
        weather.unavailable_variables && weather.unavailable_variables.length
          ? `<div class="form-hint" style="margin-top:0.75rem;"><strong>Unavailable variables:</strong> ${escapeHtml(weather.unavailable_variables.join(", "))}</div>`
          : ""
      }
      <p class="form-hint" style="margin-top:0.45rem;margin-bottom:0;">Relative humidity duration indicators are indirect atmospheric moisture proxies only and do not measure leaf wetness.</p>
    `;
  }

  function showBlobModal(title, blobUrl, contentType, filename) {
    const existing = document.getElementById("agrifield-blob-modal");
    if (existing) existing.remove();

    const isPdf = (contentType || "").toLowerCase().includes("pdf");
    const mediaHtml = isPdf
      ? `<iframe src="${blobUrl}" title="${escapeHtml(title)}" style="width:100%;height:70vh;border:1px solid var(--border);border-radius:6px;"></iframe>`
      : `<div style="text-align:center;"><img src="${blobUrl}" alt="${escapeHtml(title)}" style="max-height:70vh;margin:0 auto;border-radius:6px;" /></div>`;

    const backdrop = document.createElement("div");
    backdrop.id = "agrifield-blob-modal";
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = `
      <div class="modal-card" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
        <div class="modal-header">
          <h3 style="margin:0;font-size:1rem;">${escapeHtml(title)}</h3>
          <div style="display:flex;gap:0.5rem;">
            <a class="btn btn-secondary btn-sm" href="${blobUrl}" download="${escapeHtml(filename || "file")}">Download</a>
            <button type="button" class="btn btn-primary btn-sm" id="modal-close-btn">Close</button>
          </div>
        </div>
        <div class="modal-body">${mediaHtml}</div>
      </div>
    `;
    document.body.appendChild(backdrop);

    const close = () => {
      backdrop.remove();
      URL.revokeObjectURL(blobUrl);
    };
    backdrop.querySelector("#modal-close-btn").addEventListener("click", close);
    backdrop.addEventListener("click", (ev) => {
      if (ev.target === backdrop) close();
    });
  }

  function confirmDialog({
    title = "Confirm Action",
    message = "Are you sure?",
    confirmText = "Confirm",
    cancelText = "Cancel",
  } = {}) {
    return new Promise((resolve) => {
      const existing = document.getElementById("agrifield-confirm-modal");
      if (existing) existing.remove();

      const backdrop = document.createElement("div");
      backdrop.id = "agrifield-confirm-modal";
      backdrop.className = "modal-backdrop";
      backdrop.innerHTML = `
        <div class="modal-card" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}" style="max-width:480px;">
          <div class="modal-header">
            <h3 style="margin:0;font-size:1rem;">${escapeHtml(title)}</h3>
          </div>
          <div class="modal-body">
            <p style="margin:0 0 1.15rem;font-size:0.93rem;line-height:1.5;">${escapeHtml(message)}</p>
            <div style="display:flex;justify-content:flex-end;gap:0.5rem;flex-wrap:wrap;">
              <button type="button" class="btn btn-secondary btn-sm" id="confirm-cancel-btn">${escapeHtml(cancelText)}</button>
              <button type="button" class="btn btn-primary btn-sm" id="confirm-ok-btn">${escapeHtml(confirmText)}</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(backdrop);

      const finish = (result) => {
        backdrop.remove();
        resolve(result);
      };
      backdrop.querySelector("#confirm-cancel-btn").addEventListener("click", () => finish(false));
      backdrop.querySelector("#confirm-ok-btn").addEventListener("click", () => finish(true));
      backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) finish(false);
      });
    });
  }

  function renderAiModeBanner(aiMode, { role = "FARMER" } = {}) {
    if (!aiMode) return "";
    const isDev = aiMode.active_mode === "CNN_YOLO_DEVELOPMENT";
    if (isDev) {
      return `
        <div class="alert alert-warning" style="margin-bottom:0.85rem;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.35rem;">
            <strong>CUSTOM ML MODEL — UNDER DEVELOPMENT</strong>
            ${renderBadge("UNDER DEVELOPMENT", "badge-amber")}
          </div>
          <div style="font-size:0.88rem;line-height:1.5;">
            ${
              role === "SPECIALIST"
                ? "The custom CNN/YOLO model pipeline is currently selected globally, but it is not yet implemented. No new custom-model predictions are generated. Historical Gemini analyses (if any) remain preserved below with their original provider and model attribution."
                : "New AI image analysis is temporarily paused while the platform is in CNN / YOLO Development Mode. No predictions, confidence scores, or bounding boxes are generated."
            }
          </div>
          <ul class="evidence-list" style="margin:0.45rem 0 0;">
            <li><strong>CNN classification:</strong> Not implemented</li>
            <li><strong>YOLO object detection:</strong> Not implemented</li>
            <li><strong>Model training:</strong> Pending</li>
            <li><strong>Model integration:</strong> Pending</li>
          </ul>
        </div>
      `;
    }

    return `
      <div class="alert alert-info" style="margin-bottom:0.85rem;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.3rem;">
          <strong>AI ANALYSIS — GEMINI DEMO MODE</strong>
          ${renderBadge("IMPLEMENTED", "badge-green")}
        </div>
        <div style="font-size:0.86rem;line-height:1.5;">
          <strong>Provider:</strong> ${escapeHtml(aiMode.provider || "Google Gemini")} &middot;
          <strong>Model:</strong> ${escapeHtml(aiMode.model_name || aiMode.configured_gemini_model || "—")} &middot;
          <strong>Status:</strong> Implemented
          <div style="margin-top:0.25rem;">Results are preliminary visual observations and not confirmed diagnoses. Always consult a verified agricultural specialist before taking action.</div>
        </div>
      </div>
    `;
  }

  function renderAiAnalysisBlock(analysis) {
    if (!analysis) return "";
    const out = analysis.structured_output || {};
    const status = analysis.status || out.analysis_status || "UNKNOWN";
    const statusCls =
      status === "COMPLETED"
        ? "badge-blue"
        : status === "FAILED"
        ? "badge-red"
        : "badge-amber";

    const listHtml = (arr) =>
      Array.isArray(arr) && arr.length
        ? `<ul class="evidence-list">${arr.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`
        : `<p class="form-hint" style="margin:0.2rem 0 0.5rem;">None listed.</p>`;

    if (status === "FAILED") {
      return `
        <div class="risk-block" style="border-left:4px solid #b42318;">
          <div class="risk-block-header">
            <div>
              <strong>AI Analysis #${escapeHtml(analysis.id)} — Failed</strong>
              <div class="form-hint">Model: ${escapeHtml(analysis.model_name || "—")} &middot; ${escapeHtml(formatDateTime(analysis.created_at))}</div>
            </div>
            ${renderBadge(status, statusCls)}
          </div>
          <div class="alert alert-error" style="margin:0;font-size:0.86rem;">${escapeHtml(analysis.error_message || "Analysis could not be completed.")}</div>
        </div>
      `;
    }

    const qCheck = out.image_quality_check || {};
    const qIssues = Array.isArray(qCheck.issues) && qCheck.issues.length
      ? `<div class="alert alert-warning" style="margin:0.45rem 0;font-size:0.84rem;"><strong>Image Quality Issues:</strong> ${escapeHtml(qCheck.issues.join(" "))}</div>`
      : "";

    return `
      <div class="risk-block" style="border-left:4px solid #1d4f8a;">
        <div class="risk-block-header">
          <div>
            <div style="font-size:0.74rem;font-weight:700;letter-spacing:0.04em;color:#1d4f8a;text-transform:uppercase;">AI PRELIMINARY ANALYSIS – NOT A CONFIRMED DIAGNOSIS</div>
            <h4 style="margin:0.2rem 0 0;">Analysis #${escapeHtml(analysis.id)} — ${escapeHtml(out.most_likely_condition || humanStatus(status))}</h4>
            <div class="form-hint">
              Provider: ${escapeHtml(analysis.provider)} &middot;
              Model: ${escapeHtml(analysis.model_name || "Local quality check")} &middot;
              ${escapeHtml(formatDateTime(analysis.created_at))}
            </div>
          </div>
          <div style="display:flex;gap:0.4rem;flex-wrap:wrap;align-items:center;">
            ${renderBadge(humanStatus(status), statusCls)}
            ${out.confidence_label ? renderBadge(`Visual clarity: ${out.confidence_label}`, "badge-neutral") : ""}
          </div>
        </div>
        ${qIssues}
        ${out.farmer_friendly_explanation ? `<p style="font-size:0.92rem;margin-bottom:0.55rem;">${escapeHtml(out.farmer_friendly_explanation)}</p>` : ""}
        ${out.image_quality_observations ? `<div class="form-hint" style="margin-bottom:0.5rem;"><strong>Image observations:</strong> ${escapeHtml(out.image_quality_observations)}</div>` : ""}

        <div class="evidence-tier-title">Observed Visible Symptoms</div>
        ${listHtml(out.visible_symptoms)}

        <div class="evidence-tier-title">Possible Conditions (Preliminary)</div>
        ${listHtml(out.possible_conditions)}

        ${out.reasoning_summary ? `<div class="evidence-tier-title">Reasoning Summary</div><p style="font-size:0.88rem;color:var(--text-muted);margin:0.2rem 0 0.55rem;">${escapeHtml(out.reasoning_summary)}</p>` : ""}

        <div class="evidence-tier-title">Uncertainty &amp; Alternative Explanations</div>
        ${listHtml(out.alternative_explanations)}

        <div class="evidence-tier-title">Missing Information</div>
        ${listHtml(out.missing_information)}

        <div class="evidence-tier-title">Suggested Follow-Up Questions</div>
        ${listHtml(out.follow_up_questions)}

        ${out.specialist_review_required !== false ? `<div class="alert alert-warning" style="margin:0.5rem 0 0;font-size:0.82rem;"><strong>Specialist review recommended:</strong> Please consult a verified agricultural specialist before taking management action.</div>` : ""}
        <div class="alert alert-info" style="margin:0.5rem 0 0;font-size:0.8rem;">
          ${escapeHtml(out.disclaimer || analysis.limitations || "AI PRELIMINARY ANALYSIS – NOT A CONFIRMED DIAGNOSIS.")}
          Qualitative visual clarity labels are not calibrated probabilities.
        </div>
      </div>
    `;
  }

  function renderSoilFertilizerSummary(report, { isSpecialist = false } = {}) {
    if (!report) return "";
    const hasPh = report.soil_ph !== null && report.soil_ph !== undefined;
    const ferts = Array.isArray(report.pre_sowing_fertilizers) ? report.pre_sowing_fertilizers : [];
    const isLab = report.soil_ph_source === "LABORATORY_TEST" || report.soil_ph_source === "SOIL_HEALTH_CARD";
    const sourceBadge = hasPh
      ? report.soil_ph_source
        ? renderBadge(
            humanStatus(report.soil_ph_source),
            isLab ? "badge-green" : "badge-amber"
          )
        : renderBadge("Source not specified", "badge-neutral")
      : "";
    const originNote = hasPh && isSpecialist
      ? isLab
        ? `<div class="form-hint" style="margin-top:0.2rem;">Documented soil-test / Soil Health Card source (verify original sheet if needed).</div>`
        : `<div class="form-hint" style="margin-top:0.2rem;">Farmer-reported / field estimate — not laboratory-confirmed.</div>`
      : "";

    const fertHtml = ferts.length
      ? `<div class="table-wrap" style="margin-top:0.4rem;"><table>
           <thead><tr><th>Fertilizer</th><th>Category</th><th>Composition</th><th>Quantity</th><th>Timing / Date</th><th>Method</th></tr></thead>
           <tbody>
             ${ferts
               .map((f) => {
                 const npk = [
                   f.nutrient_n_pct != null ? `N:${f.nutrient_n_pct}%` : null,
                   f.nutrient_p_pct != null ? `P:${f.nutrient_p_pct}%` : null,
                   f.nutrient_k_pct != null ? `K:${f.nutrient_k_pct}%` : null,
                 ].filter(Boolean).join(" ");
                 const comp = [npk, f.nutrient_composition, f.other_nutrients].filter(Boolean).join(" · ") || "Not specified";
                 const qty = f.quantity != null ? `${f.quantity} ${f.quantity_unit || ""}`.trim() : "Not provided";
                 const when = [f.application_date, f.application_timing].filter(Boolean).join(" / ") || "Not specified";
                 return `<tr>
                   <td><strong>${escapeHtml(f.fertilizer_name)}</strong></td>
                   <td>${escapeHtml(f.fertilizer_category ? humanStatus(f.fertilizer_category) : "Not sure")}</td>
                   <td>${escapeHtml(comp)}</td>
                   <td>${escapeHtml(qty)}</td>
                   <td>${escapeHtml(when)}</td>
                   <td>${escapeHtml(f.application_method ? humanStatus(f.application_method) : "Not specified")}</td>
                 </tr>`;
               })
               .join("")}
           </tbody>
         </table></div>`
      : `<p class="form-hint" style="margin:0.35rem 0 0;">No pre-sowing fertilizers reported.</p>`;

    return `
      <div style="margin-top:1rem;padding-top:0.85rem;border-top:1px solid var(--border);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.45rem;">
          <div class="kv-label" style="margin:0;">Soil pH &amp; Pre-Sowing Fertilizers (Optional)</div>
          ${sourceBadge}
        </div>
        <div class="kv-grid">
          <div class="kv-item">
            <div class="kv-label">Soil pH</div>
            <div class="kv-value">${hasPh ? escapeHtml(report.soil_ph) : "Not provided"}</div>
          </div>
          <div class="kv-item">
            <div class="kv-label">Soil Test Date</div>
            <div class="kv-value">${escapeHtml(report.soil_test_date || "Not provided")}</div>
          </div>
        </div>
        ${originNote}
        <div style="margin-top:0.65rem;">
          <div class="kv-label">Fertilizers Applied Before Sowing</div>
          ${fertHtml}
        </div>
        <p class="form-hint" style="margin:0.45rem 0 0;">
          Soil pH and fertilizer entries are optional farmer-submitted records. Missing values are never assumed (pH is never defaulted to 7), and fertilizer names alone never establish nutrient excess or deficiency.
        </p>
      </div>
    `;
  }

  window.Utils = {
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
    confirmDialog,
    showBlobModal,
  };
})();
