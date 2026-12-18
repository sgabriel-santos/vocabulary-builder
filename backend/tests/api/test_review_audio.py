"""Áudio na revisão e pré-carregamento do próximo cartão (RF-007, RF-009 da E4)."""

from datetime import datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip, Card, ExampleSentence, User
from app.domain.audio import AudioStatus
from app.domain.enrichment import SentenceOrigin
from app.domain.terms import TermStatus
from tests.factories import make_audio_clip, make_card, make_enrichment, make_term
from tests.fakes.clock import FakeClock

SESSION = "/api/v1/review/session"
DAY = timedelta(days=1)


async def _card(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    context: str | None,
    ready_at: datetime,
    examples: tuple[str, ...] = (),
) -> Card:
    """Cartão novo; `examples` são frases da IA, uma por sentido (0 e 1)."""
    term = await make_term(db, user, text, occurrences=1, context_sentence=context)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    db.add_all(
        ExampleSentence(
            term_id=term.id,
            text=sentence,
            origin=SentenceOrigin.AI_GENERATED,
            position=i,
            sense_index=i,
        )
        for i, sentence in enumerate(examples)
    )
    return await make_card(db, term, due_at=ready_at, term_ready_at=ready_at)


def _ref(status: str, clip: AudioClip | None) -> dict[str, str | None]:
    return {"status": status, "clip_id": None if clip is None else str(clip.id)}


async def _clip(
    db: AsyncSession, user: User, text: str, status: AudioStatus = AudioStatus.READY
) -> AudioClip:
    return await make_audio_clip(db, user, text, status=status)


async def _session(client: AsyncClient) -> dict[str, Any]:
    response = await client.get(SESSION)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    card = body["card"]
    if card is not None:
        body["card"] = card | card["exercise"]  # campos do exercício ao lado dos do cartão
    return body


async def test_card_shows_audio_of_term_front_and_back_examples(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await _card(
        db_session,
        user,
        "give up",
        context="She gave up smoking.",
        ready_at=fake_clock.now(),
        examples=("Never give up.", "I gave it up."),
    )
    term_clip = await _clip(db_session, user, "give up")
    front_clip = await _clip(db_session, user, "She gave up smoking.", AudioStatus.FAILED)
    example_clip = await _clip(db_session, user, "Never give up.", AudioStatus.GENERATING)

    card = (await _session(auth_client))["card"]

    assert card["term"]["audio"] == _ref("ready", term_clip)
    assert card["front"]["audio"] == _ref("failed", front_clip)
    examples = {s["example"]["text"]: s["example"]["audio"] for s in card["back"]["senses"]}
    assert examples == {
        "Never give up.": _ref("generating", example_clip),
        "I gave it up.": _ref("generating", None),
    }


async def test_ai_sentence_front_has_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await _card(
        db_session, user, "give up", context=None, ready_at=fake_clock.now(),
        examples=("Never give up.",),
    )  # fmt: skip
    clip = await _clip(db_session, user, "Never give up.")

    card = (await _session(auth_client))["card"]

    assert card["front"]["kind"] == "ai_sentence"
    assert card["front"]["audio"] == _ref("ready", clip)


async def test_clips_of_other_user_or_voice_are_ignored(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    other_user: User,
    fake_clock: FakeClock,
) -> None:
    await _card(db_session, user, "give up", context=None, ready_at=fake_clock.now())
    await _clip(db_session, other_user, "give up")
    await make_audio_clip(db_session, user, "give up", voice="en-US-Old", status=AudioStatus.READY)

    card = (await _session(auth_client))["card"]

    assert card["term"]["audio"] == _ref("generating", None)


async def test_upcoming_audio_has_the_ready_term_and_front_of_the_next_card(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    # Novos recém-prontos: o mais recente vem primeiro.
    current = await _card(db_session, user, "give up", context="She gave up.", ready_at=now)
    await _card(
        db_session, user, "look after", context="Look after her.", ready_at=now - DAY,
        examples=("I look after my dog.",),
    )  # fmt: skip
    term_clip = await _clip(db_session, user, "look after")
    front_clip = await _clip(db_session, user, "Look after her.")
    await _clip(db_session, user, "I look after my dog.")
    await _clip(db_session, user, "give up")

    body = await _session(auth_client)

    assert body["card"]["card_id"] == str(current.id)
    assert body["upcoming_audio"] == [_ref("ready", term_clip), _ref("ready", front_clip)]


async def test_upcoming_audio_leaves_out_audio_not_ready(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    await _card(db_session, user, "give up", context=None, ready_at=now)
    await _card(db_session, user, "look after", context="Look after her.", ready_at=now - DAY)
    await _clip(db_session, user, "look after", AudioStatus.FAILED)

    assert (await _session(auth_client))["upcoming_audio"] == []


async def test_upcoming_audio_empty_without_a_next_card(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await _card(db_session, user, "give up", context=None, ready_at=fake_clock.now())
    await _clip(db_session, user, "give up")

    body = await _session(auth_client)

    assert body["card"] is not None
    assert body["upcoming_audio"] == []


async def test_upcoming_audio_empty_without_cards(auth_client: AsyncClient) -> None:
    body = await _session(auth_client)

    assert (body["card"], body["upcoming_audio"]) == (None, [])


async def test_grade_returns_audio_and_upcoming(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    first = await _card(db_session, user, "give up", context="She gave up.", ready_at=now)
    await _card(db_session, user, "look after", context=None, ready_at=now - DAY)
    first_term = await _clip(db_session, user, "give up")
    first_front = await _clip(db_session, user, "She gave up.")
    second_term = await _clip(db_session, user, "look after")

    response = await auth_client.post(
        f"/api/v1/cards/{first.id}/reviews",
        json={"rating": "good", "duration_ms": 1000, "version": first.version},
    )

    assert response.status_code == 200
    session = response.json()["session"]
    assert session["card"]["exercise"]["term"]["audio"] == _ref("ready", second_term)
    # O cartão respondido volta em 10 minutos: é o seguinte provável (passo antecipado).
    assert session["upcoming_audio"] == [_ref("ready", first_term), _ref("ready", first_front)]


async def test_undo_returns_audio_and_the_planned_card_as_upcoming(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    older = await _card(db_session, user, "give up", context=None, ready_at=now - 30 * DAY)
    await _card(db_session, user, "look after", context=None, ready_at=now)
    older_term = await _clip(db_session, user, "give up")
    newer_term = await _clip(db_session, user, "look after")
    graded = await auth_client.post(
        f"/api/v1/cards/{older.id}/reviews",
        json={"rating": "good", "duration_ms": 1000, "version": older.version},
    )

    response = await auth_client.post(f"/api/v1/reviews/{graded.json()['review_id']}/undo", json={})

    assert response.status_code == 200
    body = response.json()
    assert body["card"]["card_id"] == str(older.id)
    assert body["card"]["exercise"]["term"]["audio"] == _ref("ready", older_term)
    # O desfazer força o cartão restaurado; o escolhido pelo plano vem em seguida.
    assert body["upcoming_audio"] == [_ref("ready", newer_term)]
