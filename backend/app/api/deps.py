"""Dependências compartilhadas da camada HTTP."""

import random
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.auth.dto import AuthenticatedUser
from app.application.auth.resolve_session import find_session_id, resolve_session
from app.application.languages.profile import get_active_language
from app.application.practice.config import PracticeConfig
from app.application.session import SessionFactory
from app.application.suggestions.config import SuggestionConfig
from app.core.config import Settings
from app.core.container import (
    get_audio_config,
    get_audio_storage,
    get_clock,
    get_db_session,
    get_exercise_config,
    get_google_identity,
    get_password_hasher,
    get_practice_config,
    get_practice_llm_provider,
    get_practice_tts_provider,
    get_random,
    get_scheduler,
    get_session_factory,
    get_settings_dep,
    get_suggestion_config,
    get_suggestion_llm_provider,
)
from app.core.monitoring import set_monitoring_user
from app.core.rate_limit import InMemoryRateLimiter
from app.domain.audio import AudioConfig
from app.domain.exercises import ExerciseConfig
from app.domain.languages import Language
from app.ports.audio_storage import AudioStorage
from app.ports.clock import Clock
from app.ports.identity import GoogleIdentityProvider
from app.ports.llm import LLMProvider
from app.ports.password_hasher import PasswordHasher
from app.ports.scheduler import Scheduler
from app.ports.tts import TTSProvider

# scope="function": a conexão volta ao pool antes do envio da resposta, que pode ser lento.
DbSession = Annotated[AsyncSession, Depends(get_db_session, scope="function")]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
ClockDep = Annotated[Clock, Depends(get_clock)]
HasherDep = Annotated[PasswordHasher, Depends(get_password_hasher)]
SchedulerDep = Annotated[Scheduler, Depends(get_scheduler)]
SessionFactoryDep = Annotated[SessionFactory, Depends(get_session_factory)]
RandomDep = Annotated[random.Random, Depends(get_random)]


# Wrappers: as funções do container recebem `Settings` puro, que o FastAPI leria como corpo.
def audio_config(settings: SettingsDep) -> AudioConfig:
    return get_audio_config(settings)


def exercise_config(settings: SettingsDep) -> ExerciseConfig:
    return get_exercise_config(settings)


def audio_storage(settings: SettingsDep) -> AudioStorage:
    return get_audio_storage(settings)


def practice_llm_provider(settings: SettingsDep) -> LLMProvider:
    return get_practice_llm_provider(settings)


def practice_tts_provider(settings: SettingsDep) -> TTSProvider:
    return get_practice_tts_provider(settings)


def practice_config(settings: SettingsDep) -> PracticeConfig:
    return get_practice_config(settings)


def suggestion_llm_provider(settings: SettingsDep) -> LLMProvider:
    return get_suggestion_llm_provider(settings)


def suggestion_config(settings: SettingsDep) -> SuggestionConfig:
    return get_suggestion_config(settings)


def google_identity(settings: SettingsDep) -> GoogleIdentityProvider | None:
    return get_google_identity(settings)


AudioConfigDep = Annotated[AudioConfig, Depends(audio_config)]
ExerciseConfigDep = Annotated[ExerciseConfig, Depends(exercise_config)]
AudioStorageDep = Annotated[AudioStorage, Depends(audio_storage)]
PracticeLLMDep = Annotated[LLMProvider, Depends(practice_llm_provider)]
PracticeTTSDep = Annotated[TTSProvider, Depends(practice_tts_provider)]
PracticeConfigDep = Annotated[PracticeConfig, Depends(practice_config)]
SuggestionLLMDep = Annotated[LLMProvider, Depends(suggestion_llm_provider)]
SuggestionConfigDep = Annotated[SuggestionConfig, Depends(suggestion_config)]
GoogleIdentityDep = Annotated[GoogleIdentityProvider | None, Depends(google_identity)]

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def verify_origin(request: Request, settings: SettingsDep) -> None:
    """Proteção CSRF: métodos que alteram estado exigem Origin conhecido."""
    if request.method in _UNSAFE_METHODS:
        origin = request.headers.get("origin")
        if origin is None or origin not in settings.allowed_origins:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid origin")


def _hit(limiter: InMemoryRateLimiter, request: Request, message: str) -> None:
    # Atrás do Caddy, o IP real chega via --proxy-headers do uvicorn.
    key = request.client.host if request.client else "unknown"
    if not limiter.hit(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, message)


def login_rate_limit(request: Request) -> None:
    _hit(request.app.state.login_rate_limiter, request, "Too many login attempts")


def signup_rate_limit(request: Request) -> None:
    """Um contador só para o convite e o cadastro (RN-020)."""
    _hit(request.app.state.signup_rate_limiter, request, "Too many attempts")


async def current_user(
    request: Request, db: DbSession, clock: ClockDep, settings: SettingsDep
) -> AuthenticatedUser:
    token = request.cookies.get(settings.session_cookie_name)
    user = None
    if token:
        user = await resolve_session(
            db, clock, token=token, ttl=timedelta(days=settings.session_ttl_days)
        )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    set_monitoring_user(user.id)
    return user


CurrentUser = Annotated[AuthenticatedUser, Depends(current_user)]


async def current_session_id(
    request: Request, _: CurrentUser, db: DbSession, settings: SettingsDep
) -> uuid.UUID:
    token = request.cookies.get(settings.session_cookie_name, "")
    session_id = await find_session_id(db, token)
    if session_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return session_id


CurrentSessionId = Annotated[uuid.UUID, Depends(current_session_id)]


async def active_language(user: CurrentUser, db: DbSession) -> Language:
    return await get_active_language(db, user.id)


ActiveLanguageDep = Annotated[Language, Depends(active_language)]
