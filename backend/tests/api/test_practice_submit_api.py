"""`POST /practice/attempts` (RF-007 a RF-011, RN-005 a RN-008, RN-011, RN-014 a RN-016)."""

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    Card,
    PracticeAttempt,
    PracticeRound,
    PracticeRoundTerm,
    ProviderCallLog,
    ReviewLog,
    StudyDay,
    Term,
    User,
)
from app.api.deps import audio_storage, practice_llm_provider, practice_tts_provider
from app.domain.enrichment import ProviderOperation
from app.domain.review import Phase
from app.domain.terms import TermStatus
from app.ports.llm import LLMConfigError, LLMResult
from tests.factories import (
    make_call_log,
    make_card,
    make_enrichment,
    make_review_log,
    make_term,
    set_daily_limit,
)
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, fake_result
from tests.fakes.tts import FakeTTSProvider

ATTEMPTS = "/api/v1/practice/attempts"
SUGGESTED = "I gave up because I was grumpy."
_REVIEWED: dict[str, Any] = {
    "phase": Phase.REVIEW,
    "step": None,
    "stability": 5.0,
    "difficulty": 5.0,
    "reps": 3,
}


def _evaluation(term_count: int, **overrides: Any) -> dict[str, Any]:
    evaluation: dict[str, Any] = {
        "terms": [
            {
                "term": 1,
                "verdict": "awkward",
                "sense_used": "to stop trying",
                "explanation_pt": "Passado irregular: gave up.",
            },
            *(
                {"term": n, "verdict": "good", "sense_used": "irritado"}
                for n in range(2, term_count + 1)
            ),
        ],
        "corrections": [
            {"original": "gived up", "corrected": "gave up", "explanation_pt": "Irregular."}
        ],
        "suggested_text": SUGGESTED,
        "naturalness": "awkward",
        "comment_pt": "Quase lá.",
    }
    return evaluation | overrides


def _response(term_count: int, **overrides: Any) -> LLMResult:
    return fake_result(json.dumps(_evaluation(term_count, **overrides)))


@pytest.fixture
def llm(app: FastAPI) -> FakeLLMProvider:
    llm = FakeLLMProvider()
    app.dependency_overrides[practice_llm_provider] = lambda: llm
    return llm


@pytest.fixture
def tts(app: FastAPI) -> FakeTTSProvider:
    tts = FakeTTSProvider()
    app.dependency_overrides[practice_tts_provider] = lambda: tts
    return tts


@pytest.fixture
def storage(app: FastAPI, tmp_path: Path) -> InMemoryAudioStorage:
    storage = InMemoryAudioStorage(tmp_path)
    app.dependency_overrides[audio_storage] = lambda: storage
    return storage


@pytest.fixture(autouse=True)
def _providers(llm: FakeLLMProvider, tts: FakeTTSProvider, storage: InMemoryAudioStorage) -> None:
    """Nenhum teste deste arquivo chega aos provedores reais."""


async def _eligible(db: AsyncSession, user: User, text: str, **card: Any) -> Term:
    term = await make_term(db, user, text)
    await make_card(db, term, **(_REVIEWED | card))
    return term


async def _submit(client: AsyncClient, payload: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(ATTEMPTS, json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def _count(db: AsyncSession, model: type) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def _study_counts(db: AsyncSession) -> list[int]:
    return list(await db.scalars(select(StudyDay.activity_count)))


async def test_evaluated_sentence_marks_the_day_and_resubmitting_adds_up(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await _eligible(db_session, user, "give up")
    llm.add(_response(1), _response(1))

    first = await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gived up."})
    assert await _study_counts(db_session) == [1]
    await _submit(auth_client, {"round_id": first["round_id"], "text": "I gave up."})
    assert await _study_counts(db_session) == [2]

    deleted = await auth_client.delete(f"/api/v1/practice/rounds/{first['round_id']}")
    assert deleted.status_code == 204
    assert await _study_counts(db_session) == [2]


async def test_evaluated_sentence_marks_the_day_of_the_account_zone(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    fake_clock: FakeClock,
) -> None:
    user.time_zone = "America/Manaus"
    term = await _eligible(db_session, user, "give up")
    llm.add(_response(1))
    # 23:30 em Manaus, já dia seguinte em Brasília.
    now = fake_clock.now()
    fake_clock.advance(datetime(now.year, now.month, now.day + 1, 3, 30, tzinfo=UTC) - now)

    await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gave up."})

    assert list(await db_session.scalars(select(StudyDay.day))) == [now.date()]


async def test_undoing_a_grade_keeps_the_day_of_an_evaluated_sentence(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await _eligible(db_session, user, "give up")
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    card = await db_session.scalar(select(Card).where(Card.term_id == term.id))
    assert card is not None
    llm.add(_response(1))

    graded = await auth_client.post(
        f"/api/v1/cards/{card.id}/reviews",
        json={"rating": "good", "duration_ms": 1000, "version": card.version},
    )
    assert graded.status_code == 200, graded.text
    await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gave up."})
    assert await _study_counts(db_session) == [2]

    review_id = graded.json()["review_id"]
    undone = await auth_client.post(f"/api/v1/reviews/{review_id}/undo", json={})
    assert undone.status_code == 200, undone.text

    assert await _study_counts(db_session) == [1]


async def _nothing_saved(db: AsyncSession) -> bool:
    counts = [await _count(db, m) for m in (PracticeRound, PracticeRoundTerm, PracticeAttempt)]
    return counts == [0, 0, 0]


def _error(response: Any) -> dict[str, Any]:
    detail: dict[str, Any] = response.json()["detail"]
    return detail


async def test_requires_session(client: AsyncClient) -> None:
    response = await client.post(ATTEMPTS, json={"term_ids": [str(uuid.uuid4())], "text": "Hi"})

    assert response.status_code == 401


async def test_first_submit_creates_the_round_and_the_attempt(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    fake_clock: FakeClock,
) -> None:
    grumpy = await _eligible(db_session, user, "grumpy")
    give_up = await _eligible(db_session, user, "give up")
    await make_enrichment(db_session, give_up)
    llm.add(_response(2))

    body = await _submit(
        auth_client,
        {"term_ids": [str(give_up.id), str(grumpy.id)], "text": "  I gived up, I was grumpy  "},
    )

    attempt = body["attempt"]
    assert attempt["text"] == "I gived up, I was grumpy"
    assert attempt["created_at"] == fake_clock.now().isoformat().replace("+00:00", "Z")
    evaluation = attempt["evaluation"]
    assert [(t["term"], t["term_text"], t["verdict"]) for t in evaluation["terms"]] == [
        (1, "give up", "awkward"),
        (2, "grumpy", "good"),
    ]
    assert evaluation["terms"][0]["explanation_pt"] == "Passado irregular: gave up."
    assert evaluation["corrections"][0]["corrected"] == "gave up"
    assert (evaluation["suggested_text"], evaluation["naturalness"]) == (SUGGESTED, "awkward")
    assert evaluation["comment_pt"] == "Quase lá."
    assert attempt["recording"] is None

    round_terms = list(
        await db_session.scalars(select(PracticeRoundTerm).order_by(PracticeRoundTerm.position))
    )
    assert [(t.position, t.term_id, t.term_text) for t in round_terms] == [
        (1, give_up.id, "give up"),
        (2, grumpy.id, "grumpy"),
    ]
    assert str(round_terms[0].round_id) == body["round_id"]
    stored = await db_session.scalar(select(PracticeAttempt))
    assert stored is not None
    assert (stored.text, stored.naturalness, stored.suggested_text, stored.prompt_version) == (
        "I gived up, I was grumpy",
        "awkward",
        SUGGESTED,
        "evaluate_sentence.v2.en",
    )
    assert stored.evaluation["terms"][0]["verdict"] == "awkward"
    practice_round = await db_session.scalar(select(PracticeRound))
    assert practice_round is not None
    assert (practice_round.user_id, practice_round.created_at) == (user.id, fake_clock.now())

    [call] = llm.calls
    assert "1. give up — senses: (verb) to stop trying; (verb) to stop a habit" in call.user
    assert "2. grumpy — senses: none" in call.user
    assert "Learner level (CEFR): A1" in call.user
    assert "I gived up, I was grumpy" in call.user


async def test_suggested_audio_is_ready_and_served(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    tts: FakeTTSProvider,
) -> None:
    term = await _eligible(db_session, user, "give up")
    llm.add(_response(1))

    body = await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gave up."})

    audio = body["attempt"]["suggested_audio"]
    assert audio["status"] == "ready"
    assert tts.calls == [SUGGESTED]
    served = await auth_client.get(f"/api/v1/audio/{audio['clip_id']}")
    assert served.status_code == 200
    assert served.content == f"mp3:{SUGGESTED}".encode()


async def test_resubmit_adds_an_attempt_with_the_stored_terms(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await _eligible(db_session, user, "give up")
    llm.add(_response(1), _response(1, naturalness="natural"))
    first = await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gived up."})
    term.text = "give in"  # editado depois do 1º envio: a rodada guarda o texto do sorteio
    await db_session.flush()

    second = await _submit(auth_client, {"round_id": first["round_id"], "text": "I gave up."})

    assert second["round_id"] == first["round_id"]
    assert second["attempt"]["evaluation"]["terms"][0]["term_text"] == "give up"
    assert "1. give up — senses: none" in llm.calls[1].user
    assert await _count(db_session, PracticeRound) == 1
    assert await _count(db_session, PracticeAttempt) == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"text": "Hi"},
        {"round_id": str(uuid.uuid4()), "term_ids": [str(uuid.uuid4())], "text": "Hi"},
        {"term_ids": [], "text": "Hi"},
        {"term_ids": [str(uuid.uuid4()) for _ in range(5)], "text": "Hi"},
    ],
    ids=["none", "both", "empty", "five"],
)
async def test_invalid_request_shape(
    auth_client: AsyncClient, llm: FakeLLMProvider, payload: dict[str, Any]
) -> None:
    response = await auth_client.post(ATTEMPTS, json=payload)

    assert response.status_code == 422
    assert _error(response) == {"code": "practice_request_invalid"}
    assert llm.calls == []


async def test_repeated_term_ids_are_rejected(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _eligible(db_session, user, "give up")

    response = await auth_client.post(
        ATTEMPTS, json={"term_ids": [str(term.id), str(term.id)], "text": "Hi"}
    )

    assert response.status_code == 422
    assert _error(response) == {"code": "practice_request_invalid"}


@pytest.mark.parametrize(("text", "code"), [("   ", "text_required"), ("a" * 401, "too_long")])
async def test_invalid_text(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    text: str,
    code: str,
) -> None:
    term = await _eligible(db_session, user, "give up")

    response = await auth_client.post(ATTEMPTS, json={"term_ids": [str(term.id)], "text": text})

    assert response.status_code == 422
    assert _error(response) == {"code": code, "field": "text", "max": 400}
    assert llm.calls == []


async def test_text_of_400_characters_is_accepted(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await _eligible(db_session, user, "give up")
    llm.add(_response(1))

    await _submit(auth_client, {"term_ids": [str(term.id)], "text": "a" * 400})


async def test_unavailable_terms_are_listed_and_nothing_is_saved(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    other_user: User,
    llm: FakeLLMProvider,
) -> None:
    ok = await _eligible(db_session, user, "give up")
    suspended = await _eligible(db_session, user, "grumpy", suspended=True)
    new = await make_term(db_session, user, "brand new")
    await make_card(db_session, new)
    theirs = await _eligible(db_session, other_user, "carry on")
    ids = [ok.id, suspended.id, new.id, theirs.id]

    response = await auth_client.post(
        ATTEMPTS, json={"term_ids": [str(i) for i in ids], "text": "Hi"}
    )

    assert response.status_code == 409
    assert _error(response) == {
        "code": "practice_terms_unavailable",
        "term_ids": [str(i) for i in ids[1:]],
    }
    assert llm.calls == []
    assert await _nothing_saved(db_session)


async def test_term_without_card_or_deleted_is_unavailable(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "no card")
    ids = [str(term.id), str(uuid.uuid4())]

    response = await auth_client.post(ATTEMPTS, json={"term_ids": ids, "text": "Hi"})

    assert response.status_code == 409
    assert _error(response)["term_ids"] == ids


@pytest.mark.parametrize("limit", ["0.01", "0"])
async def test_daily_limit_blocks_before_the_call(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    fake_clock: FakeClock,
    limit: str,
) -> None:
    term = await _eligible(db_session, user, "give up")
    await set_daily_limit(db_session, user, limit)
    await make_call_log(db_session, user, "0.01", fake_clock.now())

    response = await auth_client.post(ATTEMPTS, json={"term_ids": [str(term.id)], "text": "Hi"})

    assert response.status_code == 409
    detail = _error(response)
    assert detail["code"] == "daily_limit_reached"
    assert (Decimal(detail["spent"]), Decimal(detail["limit"])) == (
        Decimal("0.01"),
        Decimal(limit),
    )
    assert llm.calls == []
    assert await _nothing_saved(db_session)


async def test_evaluation_failure_saves_nothing_but_the_call_log(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await _eligible(db_session, user, "give up")
    llm.add(LLMConfigError("http_403", "denied", latency_ms=10))

    response = await auth_client.post(ATTEMPTS, json={"term_ids": [str(term.id)], "text": "Hi"})

    assert response.status_code == 503
    assert _error(response) == {"code": "evaluation_unavailable"}
    assert await _nothing_saved(db_session)
    assert await _study_counts(db_session) == []
    operations = await db_session.scalars(select(ProviderCallLog.operation))
    assert list(operations) == [ProviderOperation.EVALUATE_SENTENCE]


async def test_round_of_another_user_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    llm: FakeLLMProvider,
    fake_clock: FakeClock,
) -> None:
    theirs = PracticeRound(user_id=other_user.id, language="en", created_at=fake_clock.now())
    db_session.add(theirs)
    await db_session.flush()

    response = await auth_client.post(ATTEMPTS, json={"round_id": str(theirs.id), "text": "Hi"})

    assert response.status_code == 404
    assert _error(response) == {"code": "practice_round_not_found"}
    assert llm.calls == []


async def test_missing_round_is_not_found(auth_client: AsyncClient) -> None:
    response = await auth_client.post(ATTEMPTS, json={"round_id": str(uuid.uuid4()), "text": "Hi"})

    assert response.status_code == 404


async def test_practice_does_not_touch_cards(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    llm: FakeLLMProvider,
    fake_clock: FakeClock,
) -> None:
    term = await _eligible(db_session, user, "give up", lapses=2)
    card = await db_session.scalar(select(Card).where(Card.term_id == term.id))
    assert card is not None
    await make_review_log(db_session, card, fake_clock.now())
    columns = [c for c in Card.__table__.columns]

    async def _snapshot() -> tuple[Any, ...]:
        row = (await db_session.execute(select(*columns).where(Card.id == card.id))).one()
        return (tuple(row), await _count(db_session, ReviewLog))

    before = await _snapshot()
    llm.add(_response(1), _response(1))
    first = await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gave up."})
    await _submit(auth_client, {"round_id": first["round_id"], "text": "I gave up again."})

    assert await _snapshot() == before


async def test_deleted_term_in_a_saved_round_still_allows_resubmitting(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, llm: FakeLLMProvider
) -> None:
    term = await _eligible(db_session, user, "give up")
    llm.add(_response(1), _response(1))
    first = await _submit(auth_client, {"term_ids": [str(term.id)], "text": "I gave up."})
    await db_session.execute(delete(Term).where(Term.id == term.id))

    second = await _submit(auth_client, {"round_id": first["round_id"], "text": "I gave up."})

    assert second["attempt"]["evaluation"]["terms"][0]["term_text"] == "give up"
