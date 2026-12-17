from fastapi import APIRouter

from app.api.routes import (
    admin,
    audit_logs,
    auth,
    blockchain,
    certificates,
    institutions,
    legacy,
    notifications,
    students,
    users,
    verifications,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(institutions.router)
api_router.include_router(students.router)
api_router.include_router(certificates.router)
api_router.include_router(verifications.router)
api_router.include_router(legacy.router)
api_router.include_router(blockchain.router)
api_router.include_router(admin.router)
api_router.include_router(audit_logs.router)
api_router.include_router(notifications.router)
