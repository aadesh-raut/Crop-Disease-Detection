import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database import get_db, init_db
from backend.routes.admin_routes import router as admin_management_router
from backend.routes.ai_analysis_routes import (
    admin_ai_router,
    ai_mode_router,
    farmer_ai_router,
    specialist_ai_router,
)
from backend.routes.auth_routes import router as auth_router
from backend.routes.consultation_routes import (
    farmer_cases_router,
    specialist_cases_router,
)
from backend.routes.farmer_routes import crops_router, router as farmer_reports_router
from backend.routes.role_routes import admin_router, farmer_router, specialist_router
from backend.schemas import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure database tables exist on startup without dropping existing data."""
    init_db()
    yield


app = FastAPI(
    title="Crop Health & Specialist Consultation API",
    description=(
        "Backend API for the AI-Powered Crop Disease Detection and Agricultural "
        "Specialist Consultation Platform. Phase 6: Google Gemini preliminary "
        "crop image understanding with pre-analysis image-quality checks, "
        "strict Pydantic output validation, and read-only specialist visibility."
    ),
    version="0.6.0",
    lifespan=lifespan,
)

raw_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5500,http://127.0.0.1:5500,http://localhost:3000,http://127.0.0.1:3000",
)
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(crops_router)
app.include_router(auth_router)
app.include_router(farmer_router)
app.include_router(farmer_reports_router)
app.include_router(ai_mode_router)
app.include_router(farmer_ai_router)
app.include_router(farmer_cases_router)
app.include_router(specialist_router)
app.include_router(specialist_cases_router)
app.include_router(specialist_ai_router)
app.include_router(admin_router)
app.include_router(admin_management_router)
app.include_router(admin_ai_router)


@app.get("/", tags=["System"])
def root() -> dict:
    """Basic service metadata endpoint."""
    return {
        "service": "Crop Health & Specialist Consultation API",
        "version": "0.6.0",
        "phase": "Phase 6 - Gemini Crop Image Understanding",
        "docs_url": "/docs",
    }


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify API and SQLite database connectivity."""
    try:
        db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connectivity check failed: {exc}",
        ) from exc

    gemini_configured = bool(os.getenv("GEMINI_API_KEY", "").strip())

    return HealthResponse(
        status="ok",
        database=db_status,
        gemini_configured=gemini_configured,
        phase="Phase 6 - Gemini Crop Image Understanding",
    )
