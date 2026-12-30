from fastapi import APIRouter, Depends

from app.api.deps import verify_origin
from app.api.v1 import (
    audio,
    auth,
    enrichment,
    google,
    health,
    invites,
    languages,
    practice,
    progress,
    reminders,
    review,
    settings,
    signup,
    terms,
    time_zone,
)

api_v1_router = APIRouter(prefix="/api/v1", dependencies=[Depends(verify_origin)])
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(google.router)
api_v1_router.include_router(invites.router)
api_v1_router.include_router(signup.router)
api_v1_router.include_router(terms.router)
api_v1_router.include_router(enrichment.router)
api_v1_router.include_router(settings.router)
api_v1_router.include_router(languages.router)
api_v1_router.include_router(review.router)
api_v1_router.include_router(audio.router)
api_v1_router.include_router(practice.router)
api_v1_router.include_router(progress.router)
api_v1_router.include_router(reminders.router)
api_v1_router.include_router(time_zone.router)
