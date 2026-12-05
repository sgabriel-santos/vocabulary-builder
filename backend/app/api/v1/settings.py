"""Configurações de IA do usuário: nível, interesses, limite diário, gasto e custo médio."""

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.settings import SettingsResponse, SettingsUpdateRequest
from app.api.v1.schemas.terms import ErrorResponse
from app.application.enrichment.settings_view import get_settings_view, save_settings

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
    """Não reprocessa termos: as mudanças valem para os próximos processamentos (RN-015)."""
    view = await save_settings(
        db,
        user.id,
        clock.now(),
        cefr_level=body.cefr_level,
        interests=body.interests,
        daily_cost_limit_usd=body.daily_cost_limit_usd,
    )
    return SettingsResponse.model_validate(view, from_attributes=True)
