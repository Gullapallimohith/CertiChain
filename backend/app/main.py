import asyncio
from contextlib import asynccontextmanager, suppress
import logging
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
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
from app.services.blockchain_client import inspect_blockchain_health
from app.services.blockchain_tx_service import monitor_pending_transactions
from app.services.bulk_issuance_service import process_pending_batches, recover_interrupted_batches

configure_logging(settings.DEBUG)
logger = logging.getLogger("certichain.monitor")


async def _tx_monitor_loop() -> None:
    while True:
        try:
            with SessionLocal() as db:
                monitor_pending_transactions(db)
        except Exception as exc:
            logger.debug("Blockchain tx monitor tick skipped/degraded: %s", exc)
        await asyncio.sleep(max(2, settings.TX_MONITOR_INTERVAL_SECONDS))


async def _batch_worker_loop() -> None:
    while True:
        try:
            with SessionLocal() as db:
                process_pending_batches(db, limit=2)
        except Exception as exc:
            logger.debug("Bulk batch worker tick skipped: %s", exc)
        await asyncio.sleep(max(1, settings.BATCH_WORKER_INTERVAL_SECONDS))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    monitor_task = None
    batch_task = None
    if settings.APP_ENV != "test":
        with SessionLocal() as db:
            recover_interrupted_batches(db)
        monitor_task = asyncio.create_task(_tx_monitor_loop())
        batch_task = asyncio.create_task(_batch_worker_loop())
    try:
        yield
    finally:
        for task in (monitor_task, batch_task):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task


app = FastAPI(
    title=settings.APP_NAME,
    version="0.9.0",
    description=(
        "CertiChain Backend API — Authentication, RBAC, Institution Trust Management, "
        "Student & Certificate Generation, and Live Ethereum Blockchain Registration & Verification."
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

app.include_router(api_router, prefix="/api")
app.include_router(api_router, prefix="/api/v1", include_in_schema=False)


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
