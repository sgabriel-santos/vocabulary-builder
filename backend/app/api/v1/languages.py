"""Idiomas de estudo do usuário: lista com contadores, adicionar e trocar o ativo."""

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbSession
from app.api.v1.schemas.languages import (
    AddLanguageRequest,
    AvailableLanguageOut,
    LanguagesOut,
    StudyingLanguageOut,
    SwitchLanguageRequest,
)
from app.api.v1.schemas.terms import ErrorResponse
from app.application.languages.overview import get_languages_overview
from app.application.languages.profile import add_language, switch_language
from app.domain.languages import (
    DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY,
    DEFAULT_LANGUAGE_REVIEWS_PER_DAY,
    parse_language,
    validate_language_settings,
)

router = APIRouter(prefix="/languages", tags=["languages"])

_UNAUTHORIZED: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Not authenticated"}
}
_INVALID: dict[int | str, dict[str, Any]] = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse}
}


async def _out(user: CurrentUser, db: DbSession, clock: ClockDep) -> LanguagesOut:
    view = await get_languages_overview(db, user.id, clock.now(), user.time_zone)
    return LanguagesOut(
        active=view.active,
        studying=[
            StudyingLanguageOut.model_validate(s, from_attributes=True) for s in view.studying
        ],
        available=[AvailableLanguageOut(language=lang, name=name) for lang, name in view.available],
    )


@router.get("", response_model=LanguagesOut, responses=_UNAUTHORIZED)
async def read(user: CurrentUser, db: DbSession, clock: ClockDep) -> LanguagesOut:
    return await _out(user, db, clock)


@router.post(
    "",
    response_model=LanguagesOut,
    status_code=status.HTTP_201_CREATED,
    responses=_UNAUTHORIZED | _INVALID | {status.HTTP_409_CONFLICT: {"model": ErrorResponse}},
)
async def add(
    body: AddLanguageRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> LanguagesOut:
    language = parse_language(body.language)
    settings = validate_language_settings(
        cefr_level=body.cefr_level,
        new_cards_per_day=DEFAULT_LANGUAGE_NEW_CARDS_PER_DAY,
        reviews_per_day=DEFAULT_LANGUAGE_REVIEWS_PER_DAY,
    )
    await add_language(db, clock, user.id, language, settings.cefr_level)
    return await _out(user, db, clock)


@router.put("/active", response_model=LanguagesOut, responses=_UNAUTHORIZED | _INVALID)
async def switch(
    body: SwitchLanguageRequest, user: CurrentUser, db: DbSession, clock: ClockDep
) -> LanguagesOut:
    await switch_language(db, clock, user.id, parse_language(body.language))
    return await _out(user, db, clock)
