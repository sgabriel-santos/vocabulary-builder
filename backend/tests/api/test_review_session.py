"""`GET /api/v1/review/session` (RF-004 a RF-006, RF-010 a RF-012, RN-003, RN-005, RN-019)."""

from datetime import datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, ExampleSentence, Occurrence, Term, TermEnrichment, User
from app.domain.enrichment import SentenceOrigin
from app.domain.review import Phase
from app.domain.terms import TermStatus
from tests.factories import make_card, make_enrichment, make_term
from tests.fakes.clock import FakeClock

SESSION = "/api/v1/review/session"
DAY = timedelta(days=1)
IPA = "/ɡɪv ʌp/"  # noqa: RUF001
NO_AUDIO = {"status": "generating", "clip_id": None}


async def _term(
    db: AsyncSession,
    user: User,
    text: str,
    *,
    status: TermStatus = TermStatus.READY,
    enriched: bool = True,
    **card: Any,
) -> tuple[Term, Card]:
    term = await make_term(db, user, text)
    term.status = status
    if enriched:
        await make_enrichment(db, term, ipa_us=IPA)
    created = await make_card(db, term, **card)
    return term, created


def _review_card(now: datetime, *, due_in: timedelta, interval: timedelta) -> dict[str, Any]:
    return {
        "phase": Phase.REVIEW,
        "step": None,
        "stability": interval.days or 1.0,
        "difficulty": 5.0,
        "due_at": now + due_in,
        "last_review_at": now + due_in - interval,
        "reps": 3,
    }


async def _session(client: AsyncClient, **params: Any) -> dict[str, Any]:
    response = await client.get(SESSION, params=params)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    card = body["card"]
    if card is not None:
        body["card"] = card | card["exercise"]  # campos do exercício ao lado dos do cartão
    return body


async def test_requires_session(client: AsyncClient) -> None:
    assert (await client.get(SESSION)).status_code == 401


async def test_without_cards(auth_client: AsyncClient) -> None:
    body = await _session(auth_client)

    assert body["card"] is None
    assert body["summary"] == {
        "total": 0,
        "reviews": 0,
        "new": 0,
        "beyond_limit": 0,
        "done_reviews": 0,
        "done_new": 0,
        "tomorrow_reviews": 0,
        "tomorrow_new": 0,
        "has_any_card": False,
        "goal": {"done": 0, "total": 0, "remaining": 0, "beyond": 0},
        "answers_today": 0,
        "correct_today": 0,
    }


async def test_all_done_shows_tomorrow_forecast(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    await _term(db_session, user, "tomorrow", **_review_card(now, due_in=DAY, interval=4 * DAY))
    await _term(db_session, user, "later", **_review_card(now, due_in=9 * DAY, interval=9 * DAY))

    body = await _session(auth_client)

    assert body["card"] is None
    summary = body["summary"]
    assert (summary["total"], summary["has_any_card"]) == (0, True)
    assert (summary["tomorrow_reviews"], summary["tomorrow_new"]) == (1, 0)


async def test_new_card_with_front_back_and_intervals(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term, card = await _term(db_session, user, "give up", due_at=fake_clock.now())
    db_session.add(
        Occurrence(
            term_id=term.id,
            original_text="gave up",
            context_sentence="She gave up smoking.",
            captured_at=fake_clock.now(),
            sense_index=1,
        )
    )
    db_session.add_all(
        ExampleSentence(
            term_id=term.id,
            text=text,
            translation_pt=f"{text} (pt)",
            origin=SentenceOrigin.AI_GENERATED,
            position=position,
            sense_index=sense,
        )
        for position, (text, sense) in enumerate([("Never give up.", 0), ("I gave it up.", 1)])
    )
    await db_session.flush()

    body = await _session(auth_client)

    summary = body["summary"]
    assert (summary["total"], summary["new"], summary["reviews"]) == (1, 1, 0)
    assert (summary["tomorrow_new"], summary["has_any_card"]) == (1, True)
    shown = body["card"]
    assert (shown["card_id"], shown["version"]) == (str(card.id), 1)
    assert shown["term"] == {
        "id": str(term.id),
        "text": "give up",
        "language": "en",
        "pronunciation": IPA,
        "speech_level": None,
        "speech_forms": None,
        "audio": NO_AUDIO,
    }
    assert shown["front"] == {
        "text": "She gave up smoking.",
        "highlight": [4, 11],
        "kind": "occurrence",
        "audio": NO_AUDIO,
    }
    back = shown["back"]
    assert (back["highlighted_sense"], back["sentence_translation"], back["reprocess_hint"]) == (
        1,
        None,
        False,
    )
    assert [s["index"] for s in back["senses"]] == [1, 0]
    assert back["senses"][0]["translation_pt"] == "largar"
    assert back["senses"][0]["example"] == {
        "text": "I gave it up.",
        "translation_pt": "I gave it up. (pt)",
        "audio": NO_AUDIO,
    }
    assert back["senses"][1]["example"]["text"] == "Never give up."
    assert shown["leech"] is None
    intervals = shown["intervals"]
    assert (intervals["again"], intervals["hard"], intervals["good"]) == (60, 330, 600)
    assert intervals["easy"] >= 86400


async def test_new_card_uses_the_sentence_of_the_intended_sense(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term, _ = await _term(db_session, user, "give up", due_at=fake_clock.now())
    db_session.add(
        Occurrence(
            term_id=term.id,
            original_text="give up",
            captured_at=fake_clock.now(),
            sense_index=1,
            source_text_pt="largar",
        )
    )
    db_session.add_all(
        ExampleSentence(
            term_id=term.id,
            text=text,
            origin=SentenceOrigin.AI_GENERATED,
            position=position,
            sense_index=sense,
        )
        for position, (text, sense) in enumerate([("Never give up.", 0), ("I give up gum.", 1)])
    )
    await db_session.flush()

    shown = (await _session(auth_client))["card"]

    assert shown["front"]["text"] == "I give up gum."
    assert shown["back"]["highlighted_sense"] == 1
    assert shown["back"]["senses"][0]["translation_pt"] == "largar"


async def test_ai_sentence_front_without_sense_has_hint(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _term(db_session, user, "give up")
    db_session.add(
        ExampleSentence(
            term_id=term.id,
            text="Don't give up!",
            translation_pt="Não desista!",
            origin=SentenceOrigin.AI_GENERATED,
            position=0,
        )
    )
    db_session.add(
        ExampleSentence(term_id=term.id, text="Mine: give up.", origin=SentenceOrigin.USER_WRITTEN)
    )
    await db_session.flush()

    shown = (await _session(auth_client))["card"]

    assert shown["front"] == {
        "text": "Don't give up!",
        "highlight": [6, 13],
        "kind": "ai_sentence",
        "audio": NO_AUDIO,
    }
    back = shown["back"]
    assert (back["highlighted_sense"], back["sentence_translation"], back["reprocess_hint"]) == (
        None,
        "Não desista!",
        True,
    )


async def test_ai_sentence_front_highlights_used_form(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _term(db_session, user, "give up")
    db_session.add(
        ExampleSentence(
            term_id=term.id,
            text="She is giving up now.",
            origin=SentenceOrigin.AI_GENERATED,
            position=0,
            used_form="giv",
        )
    )
    await db_session.flush()

    shown = (await _session(auth_client))["card"]

    assert shown["front"]["highlight"] == [7, 10]


async def test_front_with_only_the_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _term(db_session, user, "give up")

    shown = (await _session(auth_client))["card"]

    assert shown["front"] is None
    assert [s["index"] for s in shown["back"]["senses"]] == [0, 1]


async def test_terms_with_previous_enrichment_are_reviewable(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _term(db_session, user, "pending", status=TermStatus.PENDING)
    await _term(db_session, user, "failed", status=TermStatus.FAILED)

    assert (await _session(auth_client))["summary"]["new"] == 2


async def test_unrecognized_suspended_and_unenriched_are_left_out(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await _term(db_session, user, "unrecognized", status=TermStatus.UNRECOGNIZED, enriched=False)
    await _term(db_session, user, "suspended", suspended=True)
    await _term(db_session, user, "no enrichment", status=TermStatus.PENDING, enriched=False)

    body = await _session(auth_client)

    assert body["card"] is None
    assert body["summary"]["has_any_card"] is False


async def test_edited_definition_shows_on_the_next_read(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _term(db_session, user, "give up")
    await _session(auth_client)
    payload = dict(
        await db_session.scalar(
            select(TermEnrichment.payload).where(TermEnrichment.term_id == term.id)
        )
        or {}
    )
    payload["senses"] = [{**payload["senses"][0], "definition_pt": "edited"}, payload["senses"][1]]
    await db_session.execute(
        update(TermEnrichment).where(TermEnrichment.term_id == term.id).values(payload=payload)
    )

    shown = (await _session(auth_client))["card"]

    assert shown["back"]["senses"][0]["definition"] == "edited"


async def test_extend_brings_reviews_beyond_the_daily_limit(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    for i in range(12):
        await _term(
            db_session, user, f"due {i}", **_review_card(now, due_in=-DAY, interval=3 * DAY)
        )
    await auth_client.put(
        "/api/v1/settings",
        json={
            "language": {
                "language": "en",
                "cefr_level": "B1",
                "new_cards_per_day": 10,
                "reviews_per_day": 10,
            },
            "desired_retention": "0.90",
            "mastered_stability_days": 60,
            "leech_lapses": 5,
        },
    )

    limited = (await _session(auth_client))["summary"]
    extended = (await _session(auth_client, extend="true"))["summary"]

    assert (limited["reviews"], limited["beyond_limit"]) == (10, 2)
    assert (extended["reviews"], extended["beyond_limit"]) == (12, 0)


async def test_leech_card_reports_lapses(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    now = fake_clock.now()
    await _term(
        db_session, user, "leech", lapses=6, **_review_card(now, due_in=-DAY, interval=2 * DAY)
    )

    shown = (await _session(auth_client))["card"]

    assert shown["leech"] == {"lapses": 6}
    assert shown["intervals"]["again"] == 600


async def test_other_users_cards_never_appear(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    await _term(db_session, other_user, "theirs")

    body = await _session(auth_client)

    assert body["card"] is None
    assert body["summary"]["has_any_card"] is False
