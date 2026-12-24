import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
import logging
import uuid
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.rate_limit import limiter
from app.database.session import SessionLocal, get_db
from app.i18n.translator import localize_api_error_detail, resolve_request_language
from app.services.blockchain_client import inspect_blockchain_health
from app.services.blockchain_tx_service import monitor_pending_transactions
from app.services.bulk_issuance_service import process_pending_batches, recover_interrupted_batches
from app.services.email_service import process_email_queue
from app.services.malware_service import ping_clamav

configure_logging(settings.DEBUG, settings.LOG_DIR)
logger = logging.getLogger("certichain.monitor")

WORKER_HEARTBEATS: dict[str, str | None] = {
    "tx_monitor_last_tick": None,
    "batch_worker_last_tick": None,
    "email_worker_last_tick": None,
}


async def _tx_monitor_loop() -> None:
    while True:
        try:
            with SessionLocal() as db:
                monitor_pending_transactions(db)
            WORKER_HEARTBEATS["tx_monitor_last_tick"] = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            logger.debug("Blockchain tx monitor tick skipped/degraded: %s", exc)
        await asyncio.sleep(max(2, settings.TX_MONITOR_INTERVAL_SECONDS))


async def _batch_worker_loop() -> None:
    while True:
        try:
            with SessionLocal() as db:
                process_pending_batches(db, limit=2)
            WORKER_HEARTBEATS["batch_worker_last_tick"] = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            logger.debug("Bulk batch worker tick skipped: %s", exc)
        await asyncio.sleep(max(1, settings.BATCH_WORKER_INTERVAL_SECONDS))


async def _email_worker_loop() -> None:
    while True:
        try:
            with SessionLocal() as db:
                process_email_queue(db, limit=10)
            WORKER_HEARTBEATS["email_worker_last_tick"] = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            logger.debug("Email worker tick skipped: %s", exc)
        await asyncio.sleep(max(2, settings.EMAIL_WORKER_INTERVAL_SECONDS))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production_configuration()
    monitor_task = None
    batch_task = None
    email_task = None
    if settings.APP_ENV != "test":
        with SessionLocal() as db:
            recover_interrupted_batches(db)
        monitor_task = asyncio.create_task(_tx_monitor_loop())
        batch_task = asyncio.create_task(_batch_worker_loop())
        email_task = asyncio.create_task(_email_worker_loop())
    try:
        yield
    finally:
        for task in (monitor_task, batch_task, email_task):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "CertiChain Backend API — Authentication, TOTP MFA, RBAC, Institution Trust Management, "
        "Student & Bulk Certificate Generation, Malware Scanning, SMTP Notifications, Revocation Governance, "
        "Analytics, and Live Ethereum Blockchain Registration & Verification."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_correlation_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.exception_handler(HTTPException)
async def localized_http_exception_handler(request: Request, exc: HTTPException):
    lang = resolve_request_language(request)
    err_code, localized_detail = localize_api_error_detail(exc.detail, lang)
    headers = dict(exc.headers or {})
    headers["X-CertiChain-Lang"] = lang
    if err_code:
        headers["X-CertiChain-Error-Code"] = err_code
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": localized_detail},
        headers=headers,
    )


app.include_router(api_router, prefix="/api")
app.include_router(api_router, prefix="/api/v1", include_in_schema=False)


@app.get("/health/live", tags=["Health"])
def liveness_check() -> dict:
    return {
        "status": "alive",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/health/ready", tags=["Health"])
def readiness_check(db: Session = Depends(get_db)) -> dict:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    if not db_ok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable.",
        )

    bc = inspect_blockchain_health(db, create_reset_record=False)
    clamav = ping_clamav()
    degraded = (not bc["rpc_connected"]) or (settings.effective_malware_fail_closed and not clamav["reachable"])
    if settings.effective_malware_fail_closed and not clamav["reachable"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Malware scanner unavailable under fail-closed configuration.",
        )
    return {
        "status": "degraded" if degraded else "ready",
        "database": "connected",
        "blockchain": bc["status_label"],
        "malware_scanner": clamav["status"],
    }


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    bc = inspect_blockchain_health(db, create_reset_record=False)
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "database": "connected",
        "blockchain": {
            "status_label": bc["status_label"],
            "rpc_connected": bc["rpc_connected"],
            "expected_chain_id": bc["expected_chain_id"],
            "actual_chain_id": bc["actual_chain_id"],
            "contract_address": bc["contract_address"],
            "bytecode_present": bc["bytecode_present"],
            "deployment_identity_valid": bc["deployment_identity_valid"],
            "latest_block_number": bc["latest_block_number"],
            "pending_transactions": bc["pending_transactions"],
            "open_reconciliations": bc["open_reconciliations"],
        },
    }
