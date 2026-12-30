"""Configurações do usuário: IA (nível, interesses, uso, gasto, custo médio), revisão e áudio."""

from datetime import time
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.settings import (
    InterestsUpdateRequest,
    SettingsResponse,
    SettingsUpdateRequest,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.enrichment.settings_view import (
    get_settings_view,
    save_interests,
    save_settings,
)

router = APIRouter(prefix="/settings", tags=["settings"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}


@router.get("", response_model=SettingsResponse, responses=_UNAUTHORIZED)
async def read(user: CurrentUser, db: DbSession, clock: ClockDep) -> SettingsResponse:
    view = await get_settings_view(db, user.id, clock.now())
    return SettingsResponse.model_validate(view, from_attributes=True)


@router.put(
    "",
    response_model=SettingsResponse,
    responses=_UNAUTHORIZED | {status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse}},
)
async def save(
    body: SettingsUpdateRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> SettingsResponse:
    """Não reprocessa termos nem altera cartões: as mudanças valem dali em diante (RN-015)."""
    view = await save_settings(
        db,
        user.id,
        clock.now(),
        language=body.language.language,
        cefr_level=body.language.cefr_level,
        new_cards_per_day=body.language.new_cards_per_day,
        reviews_per_day=body.language.reviews_per_day,
        interests=body.interests,
        interest_topics=body.interest_topics,
        desired_retention=body.desired_retention,
        mastered_stability_days=body.mastered_stability_days,
        leech_lapses=body.leech_lapses,
        autoplay_term=body.autoplay_term,
        autoplay_sentence=body.autoplay_sentence,
        sound_effects=body.sound_effects,
        reminders_enabled=body.reminders_enabled,
        reminder_time=None
        if body.reminder_time is None
        else time.fromisoformat(body.reminder_time),
    )
    return SettingsResponse.model_validate(view, from_attributes=True)


@router.put(
    "/interests",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_UNAUTHORIZED | {status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse}},
)
async def save_interests_only(
    body: InterestsUpdateRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> None:
    """Passo 3 do cadastro: só os interesses, sem reenviar o resto."""
    await save_interests(db, user.id, clock.now(), topics=body.topics, text=body.text)
