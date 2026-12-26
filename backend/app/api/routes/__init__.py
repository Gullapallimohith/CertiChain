from fastapi import APIRouter

from app.api.routes import (
    admin,
    analytics,
    audit_logs,
    auth,
    batches,
    blockchain,
    certificates,
    email_otp,
    i18n,
    institutions,
    legacy,
    notifications,
    oauth,
    revocations,
    students,
    users,
    verifications,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(email_otp.router)
api_router.include_router(oauth.router)
api_router.include_router(i18n.router)
api_router.include_router(users.router)
api_router.include_router(institutions.router)
api_router.include_router(students.router)
api_router.include_router(certificates.router)
api_router.include_router(batches.router)
api_router.include_router(verifications.router)
api_router.include_router(legacy.router)
api_router.include_router(revocations.router)
api_router.include_router(analytics.router)
api_router.include_router(blockchain.router)
api_router.include_router(admin.router)
api_router.include_router(audit_logs.router)
api_router.include_router(notifications.router)
