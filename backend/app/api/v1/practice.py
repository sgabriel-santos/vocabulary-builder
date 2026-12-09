"""Prática de frases com termos sorteados (F-20)."""

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession, RandomDep
from app.api.v1.schemas.practice import DrawOut, DrawRequest
from app.application.practice.draw import draw

router = APIRouter(prefix="/practice", tags=["practice"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}


@router.post("/draws", response_model=DrawOut, responses=_UNAUTHORIZED)
async def create_draw(
    body: DrawRequest, user: CurrentUser, db: DbSession, rng: RandomDep
) -> DrawOut:
    """Sorteio inicial, "Sortear de novo" e "Trocar"; nada é gravado (RN-007)."""
    view = await draw(
        db, user.id, count=body.count, exclude_term_ids=body.exclude_term_ids, rng=rng
    )
    return DrawOut.model_validate(view, from_attributes=True)
