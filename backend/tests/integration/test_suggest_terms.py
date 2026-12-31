"""Busca a partir do português: chamadas, custo e termos existentes (RN-006 a RN-010)."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.adapters.db.models import Occurrence, ProviderCallLog, Term, User
from app.application.enrichment.budget import avg_cost_per_term, spent_today
from app.application.enrichment.errors import AiBlocked
from app.application.languages.errors import LanguageNotStudied
from app.application.suggestions import suggest as suggest_module
from app.application.suggestions.config import SuggestionConfig
from app.application.suggestions.errors import SuggestionUnavailable
from app.application.suggestions.suggest import SearchResult, SuggestDeps, suggest_terms
from app.domain.enrichment import ProcessingOutcome, ProviderOperation
from app.domain.enrichment_schema import SpeechLevel
from app.domain.languages import Language
from app.domain.suggestions import SourceTextInvalid, SuggestionOutcome
from app.ports.llm import LLMConfigError, LLMError, LLMResult, LLMTransientError
from tests.factories import (
    make_call_log,
    make_term,
    make_user_language,
    set_daily_limit,
    single_session_factory,
)
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeCall, FakeLLMProvider, fake_result

NOW = datetime(2026, 12, 30, 15, tzinfo=UTC)
CONFIG = SuggestionConfig(
    input_usd_per_mtok=Decimal("0.30"),
    output_usd_per_mtok=Decimal("2.50"),
    retry_delay_seconds=0,
)
# 1000 tokens de entrada e 1000 de saída (fake_result) aos preços acima.
CALL_COST = Decimal("0.0028")
TEXT = "zzmarker ficar de olho"


def _response(*expressions: str, **fields: Any) -> LLMResult:
    suggestions = [
        {"expression": e, "explanation_pt": "Uso.", "distinction_pt": f"Opção {i}"} | fields
        for i, e in enumerate(expressions)
    ]
    return fake_result(json.dumps({"outcome": "suggestions", "suggestions": suggestions}))


def _invalid() -> LLMResult:
    return fake_result(json.dumps({"outcome": "suggestions", "suggestions": []}))


def _transient() -> LLMTransientError:
    return LLMTransientError("timeout", f"provider echoed {TEXT}")


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    user = User(email="suggest@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    await make_user_language(db_session, user)
    return user


def _deps(db: AsyncSession, llm: FakeLLMProvider) -> SuggestDeps:
    return SuggestDeps(single_session_factory(db), llm, FakeClock(NOW), CONFIG)


async def _suggest(
    db: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    language: Language = Language.EN,
    text: str = TEXT,
) -> SearchResult:
    return await suggest_terms(_deps(db, llm), user_id=user.id, language=language, raw_text=text)


async def _logs(db: AsyncSession) -> list[ProviderCallLog]:
    return list(await db.scalars(select(ProviderCallLog).order_by(ProviderCallLog.id)))


async def test_success_on_first_call(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([_response("keep an eye on")])

    with capture_logs() as logs:
        result = await _suggest(db_session, user, llm)

    assert result.outcome == SuggestionOutcome.SUGGESTIONS
    [item] = result.suggestions
    assert (item.expression, item.existing_term, item.romanization) == (
        "keep an eye on",
        None,
        None,
    )
    [call] = llm.calls
    assert TEXT in call.user
    [log] = await _logs(db_session)
    assert (log.operation, log.success, log.term_id) == (
        ProviderOperation.SUGGEST_TERM,
        True,
        None,
    )
    assert log.estimated_cost_usd == CALL_COST
    assert log.error_message is None
    assert "zzmarker" not in str(logs)
    assert "keep an eye on" not in str(logs)
    assert await db_session.scalar(select(func.count()).select_from(Term)) == 0
    assert await db_session.scalar(select(func.count()).select_from(Occurrence)) == 0


async def test_transient_failure_then_success(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([_transient(), _response("watch")])

    result = await _suggest(db_session, user, llm)

    assert [s.expression for s in result.suggestions] == ["watch"]
    logs = await _logs(db_session)
    assert [(x.operation, x.success, x.error_code, x.error_message) for x in logs] == [
        (ProviderOperation.SUGGEST_TERM, False, "timeout", None),
        (ProviderOperation.SUGGEST_TERM, True, None, None),
    ]
    assert llm.calls[1].history == []


async def test_invalid_response_is_repaired(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([_invalid(), _response("watch")])

    await _suggest(db_session, user, llm)

    [turn] = llm.calls[1].history
    assert turn.previous_response == _invalid().text
    assert "zzmarker" not in turn.repair_instruction
    assert [x.operation for x in await _logs(db_session)] == [
        ProviderOperation.SUGGEST_TERM,
        ProviderOperation.SUGGEST_TERM_REPAIR,
    ]


@pytest.mark.parametrize(
    ("script", "code"),
    [
        ([_transient(), _transient()], "timeout"),
        ([_invalid(), _invalid()], "invalid_response"),
        ([_invalid(), _transient()], "timeout"),
    ],
)
async def test_two_failures_give_up(
    db_session: AsyncSession, user: User, script: list[LLMResult | LLMError], code: str
) -> None:
    llm = FakeLLMProvider(script)

    with capture_logs() as logs, pytest.raises(SuggestionUnavailable) as error:
        await _suggest(db_session, user, llm)

    assert error.value.code == code
    assert len(llm.calls) == 2
    stored = await _logs(db_session)
    assert len(stored) == 2
    assert all(x.error_message is None for x in stored)
    assert "zzmarker" not in str(logs)


async def test_config_error_does_not_call_again(db_session: AsyncSession, user: User) -> None:
    llm = FakeLLMProvider([LLMConfigError("auth", "bad key")])

    with pytest.raises(SuggestionUnavailable):
        await _suggest(db_session, user, llm)

    assert len(llm.calls) == 1
    assert len(await _logs(db_session)) == 1


class _Gate:
    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self, _: FakeCall) -> None:
        self.entered.set()
        await self.release.wait()


async def test_leaving_the_screen_still_records_the_cost(
    db_session: AsyncSession, user: User
) -> None:
    gate = _Gate()
    llm = FakeLLMProvider([_response("watch")], on_call=gate)

    request = asyncio.create_task(_suggest(db_session, user, llm))
    await gate.entered.wait()
    inflight = list(suggest_module._INFLIGHT)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    gate.release.set()
    await asyncio.gather(*inflight)

    assert not suggest_module._INFLIGHT
    assert await spent_today(db_session, user.id, NOW) == CALL_COST


@pytest.mark.parametrize(
    "script",
    [
        [LLMConfigError("http_400", f"echo {TEXT}")],
        [fake_result("zzmarker answer"), fake_result("zzmarker answer")],
    ],
    ids=["provider_error", "invalid_response"],
)
async def test_failure_after_leaving_the_screen_leaks_nothing(
    db_session: AsyncSession,
    user: User,
    caplog: pytest.LogCaptureFixture,
    script: list[LLMResult | LLMError],
) -> None:
    gate = _Gate()
    llm = FakeLLMProvider(script, on_call=gate)

    request = asyncio.create_task(_suggest(db_session, user, llm))
    await gate.entered.wait()
    inflight = list(suggest_module._INFLIGHT)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    gate.release.set()
    await asyncio.wait(inflight)

    assert len(await _logs(db_session)) == len(script)
    assert "zzmarker" not in caplog.text


async def test_limit_reached_does_not_call_the_provider(
    db_session: AsyncSession, user: User
) -> None:
    await set_daily_limit(db_session, user, "0.10")
    await make_call_log(db_session, user, "0.20", NOW)
    llm = FakeLLMProvider()

    with pytest.raises(AiBlocked):
        await _suggest(db_session, user, llm)

    assert llm.calls == []


@pytest.mark.parametrize(
    ("language", "text", "error"),
    [
        (Language.KO, "bom dia", LanguageNotStudied),
        (Language.EN, "!!!", SourceTextInvalid),
    ],
)
async def test_refused_before_the_provider(
    db_session: AsyncSession,
    user: User,
    language: Language,
    text: str,
    error: type[Exception],
) -> None:
    llm = FakeLLMProvider()

    with pytest.raises(error):
        await _suggest(db_session, user, llm, language, text)

    assert llm.calls == []


async def test_existing_terms_are_only_the_users_in_that_language(
    db_session: AsyncSession, user: User
) -> None:
    other = User(email="other-suggest@example.com", password_hash="x")
    db_session.add(other)
    await db_session.flush()
    mine = await make_term(db_session, user, "Watch")
    await make_term(db_session, user, "keep an eye on", language=Language.KO)
    await make_term(db_session, other, "look after")
    llm = FakeLLMProvider([_response("to watch", "keep an eye on", "look after")])

    result = await _suggest(db_session, user, llm)

    refs = [s.existing_term for s in result.suggestions]
    assert refs[0] is not None
    assert (refs[0].id, refs[0].text) == (mine.id, mine.text)
    assert refs[1:] == [None, None]


async def test_korean_suggestion_carries_romanization_and_speech_level(
    db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, Language.KO, active=False)
    llm = FakeLLMProvider(
        [_response("안녕하세요", romanization="annyeonghaseyo", speech_level="polite")]
    )

    result = await _suggest(db_session, user, llm, Language.KO, "bom dia")

    [item] = result.suggestions
    assert (item.romanization, item.speech_level) == ("annyeonghaseyo", SpeechLevel.POLITE)


async def test_search_cost_does_not_change_the_average_per_term(
    db_session: AsyncSession, user: User
) -> None:
    await make_call_log(
        db_session,
        user,
        "0.010",
        NOW,
        processing_id=uuid.uuid4(),
        outcome=ProcessingOutcome.READY,
    )

    await _suggest(db_session, user, FakeLLMProvider([_response("watch")]))

    assert await avg_cost_per_term(db_session, user.id, NOW) == Decimal("0.010")
    assert await spent_today(db_session, user.id, NOW) == Decimal("0.010") + CALL_COST
