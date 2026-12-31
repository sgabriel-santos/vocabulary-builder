"""Isolamento entre usuários (RF-017, critério 8): o usuário A nunca lê nem altera dados do B."""

import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from httpx import AsyncClient
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AudioClip,
    Card,
    ExampleSentence,
    Occurrence,
    PracticeAttempt,
    PracticeRound,
    PracticeRoundTerm,
    PushDevice,
    ReminderPreferences,
    ReviewLog,
    Term,
    TermEnrichment,
    User,
)
from app.api.deps import audio_storage, suggestion_llm_provider
from app.domain.audio import AudioStatus, storage_key
from app.domain.enrichment import SentenceOrigin
from app.domain.practice import recording_key
from app.domain.review import Phase
from tests.factories import (
    make_audio_clip,
    make_card,
    make_enrichment,
    make_practice_attempt,
    make_practice_round,
    make_push_device,
    make_reminder_preferences,
    make_review_log,
    make_study_day,
    make_term,
    make_user_session,
)
from tests.fakes.audio_storage import InMemoryAudioStorage
from tests.fakes.llm import FakeLLMProvider, fake_result

_AT = datetime(2026, 1, 10, tzinfo=UTC)
_OTHER_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
_DATA_MODELS = (
    Term,
    Occurrence,
    ExampleSentence,
    TermEnrichment,
    Card,
    ReviewLog,
    PracticeRound,
    PracticeRoundTerm,
    PracticeAttempt,
    AudioClip,
)


@dataclass
class Ids:
    term: uuid.UUID
    second_term: uuid.UUID
    occurrence: uuid.UUID
    sentence: uuid.UUID
    card: uuid.UUID
    review: uuid.UUID
    round: uuid.UUID
    attempt: uuid.UUID
    recording: uuid.UUID
    clip: uuid.UUID


_REVIEWED: dict[str, Any] = {
    "phase": Phase.REVIEW,
    "step": None,
    "stability": 5.0,
    "difficulty": 5.0,
    "reps": 3,
}
_FILE = b"\0\0\0\x18ftypM4A " + b"\x01" * 40


@pytest.fixture
def storage(app: FastAPI, tmp_path: Path) -> InMemoryAudioStorage:
    storage = InMemoryAudioStorage(tmp_path)
    app.dependency_overrides[audio_storage] = lambda: storage
    return storage


@pytest.fixture
async def foreign(
    db_session: AsyncSession, other_user: User, user: User, storage: InMemoryAudioStorage
) -> Ids:
    db = db_session
    term = await make_term(db, other_user, "give up", occurrences=1, context_sentence="I give up.")
    second = await make_term(db, other_user, "grumpy")
    await make_enrichment(db, term)
    sentence = ExampleSentence(
        term_id=term.id, text="Never give up.", origin=SentenceOrigin.USER_WRITTEN.value
    )
    db.add(sentence)
    card = await make_card(db, term, **_REVIEWED)
    review = await make_review_log(db, card, _AT)
    practice_round = await make_practice_round(db, other_user, [term, second])
    attempt = await make_practice_attempt(db, practice_round, term_count=2)
    recording_id = uuid.uuid4()
    attempt.recording_id = recording_id
    attempt.recording_mime_type = "audio/mp4"
    attempt.recording_size_bytes = 10
    attempt.recorded_at = _AT
    clip = await make_audio_clip(db, other_user, "give up", status=AudioStatus.READY)
    await make_study_day(db, other_user, _AT.date())
    await db.flush()
    # O arquivo existe também sob a chave do usuário que consulta: só o filtro do banco o protege.
    for owner in (other_user, user):
        storage.files[storage_key(owner.id, clip.id)] = _FILE
        storage.files[recording_key(owner.id, recording_id, "audio/mp4")] = _FILE
    occurrence = await db.scalar(select(Occurrence.id).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    return Ids(
        term.id,
        second.id,
        occurrence,
        sentence.id,
        card.id,
        review.id,
        practice_round.id,
        attempt.id,
        recording_id,
        clip.id,
    )


async def _snapshot(db: AsyncSession) -> dict[str, list[tuple[Any, ...]]]:
    db.expire_all()
    result: dict[str, list[tuple[Any, ...]]] = {}
    for model in _DATA_MODELS:
        columns = [column.key for column in inspect(model).mapper.column_attrs]
        rows = (await db.execute(select(*(getattr(model, c) for c in columns)))).all()
        result[model.__tablename__] = sorted(tuple(map(repr, row)) for row in rows)
    return result


@dataclass(frozen=True)
class Probe:
    method: str
    template: str
    body: dict[str, Any] | None = None
    content: bytes | None = None
    headers: dict[str, str] | None = None
    # Resposta aceita além de 404 (a rota já devolve outro código para "não é seu").
    statuses: tuple[int, ...] = (404,)


PROBES: list[Probe] = [
    Probe("GET", "/terms/{term}"),
    Probe("PATCH", "/terms/{term}", {"notes": "hacked"}),
    Probe("DELETE", "/terms/{term}"),
    Probe("PUT", "/terms/{term}/occurrences/{occurrence}", {"context_sentence": "x"}),
    Probe("DELETE", "/terms/{term}/occurrences/{occurrence}"),
    Probe(
        "PATCH", "/terms/{term}/enrichment", {"senses": [{"index": 0, "definition_pt": "hacked"}]}
    ),
    Probe("POST", "/terms/{term}/sentences", {"text": "I give up now."}),
    Probe("PATCH", "/terms/{term}/sentences/{sentence}", {"text": "Hacked."}),
    Probe("DELETE", "/terms/{term}/sentences/{sentence}"),
    Probe("POST", "/terms/{term}/reprocess"),
    Probe("POST", "/terms/{term}/merge", {"target_id": "{mine}", "target_text": "x"}),
    Probe(
        "POST",
        "/terms/{mine}/merge",
        {"target_id": "{term}", "target_text": "give up"},
        statuses=(404, 409),
    ),
    Probe("POST", "/terms/{term}/merge/dismiss"),
    Probe("POST", "/cards/{card}/reviews", {"rating": "good", "duration_ms": 1000, "version": 1}),
    Probe("POST", "/cards/{card}/exercise/reveal", {"kind": "switch", "version": 1}),
    Probe(
        "POST",
        "/cards/{card}/exercise/hint",
        {"version": 1, "gap_sentence_id": "00000000-0000-7000-8000-000000000000"},
    ),
    Probe("PATCH", "/cards/{card}", {"suspended": True}),
    Probe("POST", "/reviews/{review}/undo", {"extend": False}),
    Probe("GET", "/practice/rounds/{round}"),
    Probe("DELETE", "/practice/rounds/{round}"),
    Probe(
        "PUT",
        "/practice/attempts/{attempt}/recording",
        content=b"\0\0\0\x18ftypM4A " + b"\x01" * 40,
        headers={"Content-Type": "audio/mp4"},
    ),
    Probe("GET", "/practice/recordings/{recording}"),
    Probe("GET", "/audio/{clip}"),
    Probe("POST", "/audio/{clip}/retry"),
]


def _fill(value: Any, values: dict[str, str]) -> Any:
    if isinstance(value, str):
        return value.format(**values)
    if isinstance(value, dict):
        return {k: _fill(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, values) for v in value]
    return value


@pytest.mark.parametrize("probe", PROBES, ids=lambda p: f"{p.method} {p.template}")
async def test_other_users_data_is_not_found_and_untouched(
    probe: Probe,
    auth_client: AsyncClient,
    db_session: AsyncSession,
    foreign: Ids,
    user: User,
) -> None:
    mine = await make_term(db_session, user, "my own")
    values = {
        "term": str(foreign.term),
        "occurrence": str(foreign.occurrence),
        "sentence": str(foreign.sentence),
        "card": str(foreign.card),
        "review": str(foreign.review),
        "round": str(foreign.round),
        "attempt": str(foreign.attempt),
        "recording": str(foreign.recording),
        "clip": str(foreign.clip),
        "mine": str(mine.id),
    }
    mine.merge_target_id = foreign.term
    await db_session.flush()
    before = await _snapshot(db_session)

    response = await auth_client.request(
        probe.method,
        "/api/v1" + probe.template.format(**values),
        json=_fill(probe.body, values),
        content=probe.content,
        headers=probe.headers,
    )

    assert response.status_code in probe.statuses, response.text
    assert await _snapshot(db_session) == before


async def test_attempt_with_other_users_terms_or_round_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, foreign: Ids, user: User
) -> None:
    before = await _snapshot(db_session)

    with_terms = await auth_client.post(
        "/api/v1/practice/attempts", json={"term_ids": [str(foreign.term)], "text": "I give up."}
    )
    with_round = await auth_client.post(
        "/api/v1/practice/attempts", json={"round_id": str(foreign.round), "text": "I give up."}
    )

    assert with_terms.status_code == 409, with_terms.text
    assert with_round.status_code == 404, with_round.text
    assert await _snapshot(db_session) == before


async def test_lists_show_nothing_of_the_other_user(
    auth_client: AsyncClient, foreign: Ids, user: User
) -> None:
    terms = await auth_client.get("/api/v1/terms")
    rounds = await auth_client.get("/api/v1/practice/rounds")
    session = await auth_client.get("/api/v1/review/session")
    languages = await auth_client.get("/api/v1/languages")
    settings = await auth_client.get("/api/v1/settings")

    assert terms.json()["items"] == []
    assert rounds.json()["items"] == []
    assert [(s["language"], s["due_count"]) for s in languages.json()["studying"]] == [("en", 0)]
    summary = session.json()["summary"]
    assert session.json()["card"] is None
    assert summary["has_any_card"] is False
    assert summary.pop("goal") == {"done": 0, "total": 0, "remaining": 0, "beyond": 0}
    assert {k: v for k, v in summary.items() if k != "has_any_card"} == dict.fromkeys(
        (k for k in summary if k != "has_any_card"), 0
    )
    for response in (terms, rounds, session, languages, settings):
        assert response.status_code == 200, response.text
        for foreign_id in (foreign.term, foreign.card, foreign.round, foreign.attempt):
            assert str(foreign_id) not in response.text


async def test_progress_and_counts_show_nothing_of_the_other_user(
    auth_client: AsyncClient, foreign: Ids
) -> None:
    progress = await auth_client.get("/api/v1/progress")
    calendar = await auth_client.get("/api/v1/progress/calendar", params={"month": f"{_AT:%Y-%m}"})
    counts = await auth_client.get("/api/v1/terms/counts")

    assert progress.json()["situation"] == "never"
    assert progress.json()["total_days"] == 0
    assert progress.json()["first_day"] is None
    assert calendar.json()["days"] == []
    assert set(counts.json().values()) == {0}


def test_every_route_with_a_path_parameter_has_a_probe(app: FastAPI) -> None:
    covered = {(p.method, p.template) for p in PROBES}
    pattern = re.compile(r"\{(\w+)(?::[^}]*)?\}")
    missing: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not pattern.search(route.path):
            continue
        template = route.path.removeprefix("/api/v1")
        for method in route.methods - {"HEAD", "OPTIONS"}:
            normalized = pattern.sub(lambda m: "{" + m.group(1) + "}", template)
            if not any(m == method and _same_shape(t, normalized) for m, t in covered):
                missing.append(f"{method} {route.path}")
    assert not missing, f"rotas com parâmetro de caminho sem teste de isolamento: {missing}"


def _same_shape(probe_template: str, route_template: str) -> bool:
    def shape(path: str) -> list[str]:
        return ["{}" if p.startswith("{") else p for p in path.split("/")]

    return shape(probe_template) == shape(route_template)


async def test_reminders_offers_and_devices_of_the_other_user_stay_untouched(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    session = await make_user_session(db_session, other_user)
    await make_push_device(db_session, session, endpoint="https://fcm.googleapis.com/fcm/send/b")
    await make_reminder_preferences(db_session, other_user, offers_count=1, last_offer_at=_AT)

    state = await auth_client.get("/api/v1/reminders")
    await auth_client.post("/api/v1/reminders/offers", json={"offer": "first"})
    await auth_client.put(
        "/api/v1/reminders/device",
        json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/a",
            "p256dh": "BAEB" + "AQEB" * 20 + "AQE",
            "auth": "AgICAgICAgICAgICAgICAg",
            "activate": True,
        },
    )

    assert state.json()["status"] == "never"
    row = (
        await db_session.scalars(
            select(ReminderPreferences)
            .where(ReminderPreferences.user_id == other_user.id)
            .execution_options(populate_existing=True)
        )
    ).one()
    assert (row.enabled, row.offers_count, row.last_offer_at) == (True, 1, _AT)
    endpoints = await db_session.scalars(
        select(PushDevice.endpoint).where(PushDevice.session_id == session.id)
    )
    assert list(endpoints) == ["https://fcm.googleapis.com/fcm/send/b"]


async def test_time_zone_of_the_other_user_stays_untouched(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    other_user.time_zone = "Asia/Seoul"
    await db_session.flush()

    response = await auth_client.put(
        "/api/v1/time-zone", json={"time_zone": "America/Manaus", "device": "phone"}
    )

    assert response.json() == {"time_zone": "America/Manaus", "changed": True}
    await db_session.refresh(other_user)
    assert (other_user.time_zone, other_user.time_zone_changed_at) == ("Asia/Seoul", None)


async def test_suggestions_do_not_reveal_the_other_users_terms(
    app: FastAPI, auth_client: AsyncClient, db_session: AsyncSession, foreign: Ids
) -> None:
    suggestion = {"expression": "give up", "explanation_pt": "Uso."}
    llm = FakeLLMProvider(
        [fake_result(json.dumps({"outcome": "suggestions", "suggestions": [suggestion]}))]
    )
    app.dependency_overrides[suggestion_llm_provider] = lambda: llm
    before = await _snapshot(db_session)

    response = await auth_client.post(
        "/api/v1/terms/suggestions", json={"language": "en", "text": "desistir"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["suggestions"][0]["existing_term"] is None
    assert str(foreign.term) not in response.text
    assert await _snapshot(db_session) == before


async def test_saving_from_portuguese_ignores_the_other_users_term(
    auth_client: AsyncClient, db_session: AsyncSession, foreign: Ids
) -> None:
    before = await _snapshot(db_session)

    response = await auth_client.post(
        "/api/v1/terms/from-portuguese",
        json={"language": "en", "term": "give up", "source_text": "desistir"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["created"] is True
    assert response.json()["term"]["id"] != str(foreign.term)
    after = await _snapshot(db_session)
    assert all(row in after for row in before)
