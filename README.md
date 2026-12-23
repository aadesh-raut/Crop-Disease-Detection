# Crop Disease Detection & Agricultural Specialist Consultation Platform

Full-stack web application prototype designed to help farmers submit crop-health reports, assess weather-based environmental disease risks using evidence-tiered rules, receive future AI-assisted image understanding (via Google Gemini API), and consult verified agricultural specialists.

> **Current Status — Phase 6 Complete (Gemini Crop Image Understanding Integrated)**
> Implemented and tested:
> - **Phases 1–5:** FastAPI foundation, SQLAlchemy/Alembic schema, Argon2id + JWT RBAC, crop reports, Open-Meteo weather integration, evidence-tiered risk engine (`0.2.0-evidence-tiered`), specialist verification + consultation workflow, and responsive HTML/CSS/Vanilla JS frontend.
> - **Phase 6:** Server-side Google Gemini API integration (`backend/gemini_service.py`, `google-genai 3.12.0`), independent Pillow image-quality checker (`backend/image_quality.py`), existing `AIAnalysisResult` table reused (zero migration needed), explicit user-triggered farmer analysis + cooldown, read-only specialist AI observations, admin oversight stats, and frontend integration clearly labeled `AI PRELIMINARY ANALYSIS – NOT A CONFIRMED DIAGNOSIS`.
>
> **Scope note:** No custom CNN/YOLO training or specialist credential document screening via Gemini is implemented. No live Gemini calls are made in automated tests.

## Running Backend & Frontend Together

```bash
# Terminal 1 — Backend API (use --port 8001 if 8000 is occupied)
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env           # Configure JWT_SECRET_KEY (leave GEMINI_API_KEY blank for now)
alembic upgrade head           # Current head: 0005_phase4_verification_and_cases

# Create first admin account (interactive prompt; public admin signup is disabled)
.venv/bin/python -m backend.scripts.create_admin \
    --full-name "Platform Admin" \
    --email admin@example.com \
    --phone "+910000000000"

uvicorn backend.main:app --reload --port 8001

# Terminal 2 — Frontend static server (matches default FastAPI CORS origin)
python3 -m http.server 5500 --directory frontend --bind 127.0.0.1

# Automated backend test suite (isolated temp SQLite DBs; mocked weather API)
.venv/bin/python -m pytest -v
```

- Frontend Landing Page: `http://127.0.0.1:5500/index.html`
- Swagger UI: `http://127.0.0.1:8001/docs`
- Health check: `http://127.0.0.1:8001/health`

## Frontend Structure

```text
frontend/
├── index.html                           # Landing page
├── login.html                           # Role-aware login
├── register-farmer.html                 # Farmer signup
├── register-specialist.html             # Specialist application + doc upload
├── css/ (style.css, auth.css, dashboard.css, components.css)
├── js/  (config.js, utils.js, api.js, auth.js, farmer.js, specialist.js, admin.js)
└── pages/
    ├── farmer-dashboard.html
    ├── farmer-reports.html
    ├── farmer-report-create.html
    ├── farmer-consultations.html
    ├── specialist-dashboard.html
    ├── specialist-verification.html
    ├── specialist-cases.html
    ├── specialist-case-detail.html
    ├── admin-dashboard.html
    ├── admin-specialists.html
    └── admin-cases.html
```

## Supported Crops & Diseases (Evidence-Tiered Environmental Screening)

- **Tomato:** Early blight (*Alternaria solani*), Late blight (*Phytophthora infestans*)
- **Soybean:** Soybean rust (*Phakopsora pachyrhizi*), Yellow mosaic disease (*Mungbean yellow mosaic India virus* [MYMIV] in North/Central/East India; *Mungbean yellow mosaic virus* [MYMV] in South/West India; transmitted by *Bemisia tabaci*)

Rules live in [backend/config/disease_rules.json](backend/config/disease_rules.json) and citations in [backend/config/disease_evidence.json](backend/config/disease_evidence.json). `UNSUPPORTED` parameters receive zero numerical weight. Physical leaf wetness duration is never fabricated or equated to relative humidity/rainfall.

## Open-Meteo Weather Integration

Implemented in [backend/weather.py](backend/weather.py):
- Recent windows (within 5 days): `https://api.open-meteo.com/v1/forecast`
- Historical windows: `https://archive-api.open-meteo.com/v1/archive`
- Daily & hourly variables: temperature (mean/min/max), relative humidity, precipitation sum, wind speed; derived proxies include `max_consecutive_hours_rh_gte_90_pct`, `max_consecutive_dry_days`, and `days_tmax_gt_33c`. `leaf_wetness_hours` is always `None`.
- Timeout handling (`OPEN_METEO_TIMEOUT_SECONDS`), error/partial states, and 6-hour caching.

## Specialist Verification Workflow

1. Applicant submits `POST /api/auth/register/specialist` (role `SPECIALIST`, status `PENDING`, private document saved with UUID filename).
2. Applicant can inspect status via `GET /api/specialist/verification-status` and own document via `GET /api/specialist/documents/{document_id}`, **but receives `403` on all dashboard/case endpoints until `APPROVED`.**
3. Human `ADMIN` reviews credentials/documents and updates status via `PATCH /api/admin/specialists/{profile_id}/verification`.
4. **Allowed transitions (`backend/workflows.py`):**
   - `PENDING` → `UNDER_REVIEW`, `AI_REVIEWED`, `MORE_INFORMATION_REQUIRED`, `APPROVED`, `REJECTED`
   - `AI_REVIEWED` → `UNDER_REVIEW`, `MORE_INFORMATION_REQUIRED`, `APPROVED`, `REJECTED`
   - `MORE_INFORMATION_REQUIRED` → `UNDER_REVIEW`, `APPROVED`, `REJECTED`
   - `UNDER_REVIEW` → `MORE_INFORMATION_REQUIRED`, `APPROVED`, `REJECTED`
   - `APPROVED` → `UNDER_REVIEW`, `MORE_INFORMATION_REQUIRED`, `REJECTED`
   - `REJECTED` → `UNDER_REVIEW`
   - `reason` is mandatory for `REJECTED` and `MORE_INFORMATION_REQUIRED`. Every change logs an immutable `SpecialistVerificationHistory` entry.

## Consultation Workflow & Case Status Transitions

- **Duplicate prevention:** Unique constraint on `specialist_cases.crop_report_id` (returns `409`).
- **Atomic acceptance:** Conditional SQL `UPDATE ... WHERE specialist_id IS NULL AND status = 'OPEN'` prevents two specialists from claiming the same case concurrently.
- **Role-restricted transitions:**
  - `FARMER`: `OPEN → CANCELLED`; sending a message on `WAITING_FOR_FARMER` automatically moves to `UNDER_REVIEW`.
  - `SPECIALIST` (must be `APPROVED` and assigned): `ACCEPTED/UNDER_REVIEW/WAITING_FOR_FARMER/RESPONDED → UNDER_REVIEW | WAITING_FOR_FARMER | RESPONDED | RESOLVED`; `RESOLVED → CLOSED`.
  - `ADMIN`: full operational oversight, reassignment to any `APPROVED` specialist, and controlled reopen (`CLOSED → UNDER_REVIEW`).
- **Immutability:** Earlier `SpecialistResponse` records and `CaseMessage` rows are preserved; `CaseAssignmentHistory` tracks creation, acceptance, reassignment, response submission, cancellation, and status changes.

## API Endpoint Summary

### System & Auth
- `GET /`, `GET /health`
- `POST /api/auth/register/farmer`, `POST /api/auth/register/specialist` (supports optional `additional_details`), `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`

### Farmer (`FARMER` only + ownership checks)
- `GET /api/farmer/me`
- `POST /api/farmer/reports`, `GET /api/farmer/reports`, `GET /api/farmer/reports/{report_id}`, `GET /api/farmer/reports/{report_id}/image`
- `POST /api/farmer/reports/{report_id}/assess-risk`, `GET /api/farmer/reports/{report_id}/assessments`
- `POST /api/farmer/cases`, `GET /api/farmer/cases`, `GET /api/farmer/cases/{case_id}`
- `GET /api/farmer/cases/{case_id}/responses`
- `GET /api/farmer/cases/{case_id}/messages`, `POST /api/farmer/cases/{case_id}/messages`
- `POST /api/farmer/cases/{case_id}/cancel`

### Specialist (`SPECIALIST` + `APPROVED` required except status/own doc)
- `GET /api/specialist/verification-status`, `GET /api/specialist/documents/{document_id}` (owner or `ADMIN`)
- `GET /api/specialist/dashboard`
- `GET /api/specialist/cases/available`, `GET /api/specialist/cases/assigned`
- `POST /api/specialist/cases/{case_id}/accept`
- `GET /api/specialist/cases/{case_id}`, `GET /api/specialist/cases/{case_id}/image`
- `PATCH /api/specialist/cases/{case_id}/status`
- `POST /api/specialist/cases/{case_id}/responses`, `POST /api/specialist/cases/{case_id}/request-info`
- `GET /api/specialist/cases/{case_id}/messages`, `POST /api/specialist/cases/{case_id}/messages`
- `GET /api/specialist/cases/{case_id}/history`

### Administrator (`ADMIN` only)
- `GET /api/admin/overview`, `GET /api/admin/stats`, `GET /api/admin/users`
- `GET /api/admin/specialists`, `GET /api/admin/specialists/pending`, `GET /api/admin/specialists/{profile_id}`
- `GET /api/admin/specialists/{profile_id}/documents/{document_id}`
- `PATCH /api/admin/specialists/{profile_id}/verification`, `GET /api/admin/specialists/{profile_id}/verification-history`
- `GET /api/admin/cases`, `GET /api/admin/cases/{case_id}`, `GET /api/admin/cases/{case_id}/image`
- `GET /api/admin/cases/{case_id}/messages`, `POST /api/admin/cases/{case_id}/reassign`
- `PATCH /api/admin/cases/{case_id}/status`, `GET /api/admin/cases/{case_id}/history`

## Example API Request & Response

**Admin approves specialist (`PATCH /api/admin/specialists/1/verification`):**
```json
{
  "new_status": "APPROVED",
  "remarks": "Verified certificate ID against MPKV records."
}
```

**Farmer creates case (`POST /api/farmer/cases`):**
```json
{
  "crop_report_id": 1,
  "priority": "HIGH"
}
```

**Specialist submits structured response (`POST /api/specialist/cases/1/responses`):**
```json
{
  "observations": "Concentric brown rings on lower senescing leaves.",
  "preliminary_assessment": "Symptoms consistent with early blight.",
  "recommendations": "Remove severely infected lower leaves and consult local extension.",
  "follow_up_instructions": "Re-check new canopy growth in 7 days.",
  "follow_up_required": true
}
```

## Security & Role Restrictions

- Argon2id password hashing + JWT HS256 bearer validation with role re-check against DB.
- Unapproved (`PENDING`, `UNDER_REVIEW`, `AI_REVIEWED`, `MORE_INFORMATION_REQUIRED`, `REJECTED`) specialists cannot access dashboard or case endpoints (`403`).
- Farmers never receive raw server paths, private specialist documents, or internal `admin_notes`.
- Specialists cannot view, download images from, message, or modify another specialist's assigned case (`403`).
- Private files served via authenticated endpoints with `X-Content-Type-Options: nosniff`.
- All queries use SQLAlchemy ORM (parameterized SQL).

### Phase 6: Gemini Crop Image Analysis (Server-Side Only)
- `POST /api/farmer/reports/{report_id}/ai-analysis` — explicit user trigger (`FARMER` owner only; runs Pillow quality checks first, enforces cooldown `GEMINI_MIN_REANALYZE_SECONDS`, appends to `ai_analysis_results`)
- `GET /api/farmer/reports/{report_id}/ai-analyses` — farmer's analysis history
- `GET /api/farmer/reports/{report_id}/ai-analyses/{analysis_id}` — single owned analysis
- `GET /api/specialist/cases/{case_id}/ai-analyses` — read-only history for assigned `APPROVED` specialist
- `GET /api/admin/ai-analyses`, `GET /api/admin/ai-analyses/stats` — admin oversight & usage metrics

#### One-Time Deliberate Live Gemini Smoke Test
1. Create `.env` from `.env.example` and set `GEMINI_API_KEY=<your-key>` and `GEMINI_MODEL=gemini-3.5-flash` (verify that model ID is enabled in your Google AI Studio project — no automatic fallback occurs).
2. Restart FastAPI (`uvicorn backend.main:app --reload --port 8001`).
3. Verify `GET http://127.0.0.1:8001/health` shows `"gemini_configured": true`.
4. Log in as a farmer on `http://127.0.0.1:5500/login.html`, open a report with a clear leaf photo, and click **Analyze Crop Image** **once**.
5. Monitor actual quota & usage in Google AI Studio (`https://aistudio.google.com/`).

## Known Limitations & Future Phases

- Google Gemini integration (`backend/gemini_service.py`) for preliminary image symptom analysis, explanations, follow-up questions, case summaries, and document screening is not yet implemented.
- Frontend pages (`frontend/`) are not yet built.
- Stateless JWT logout has no server-side revocation list yet.
- Quantitative whitefly count per plant (for provisional >12/plant MP MYMIV rule) is not yet a structured field.
- One active/historical case per `crop_report_id` (unique FK); reopening requires admin transition rather than creating a second case row on the same report.
