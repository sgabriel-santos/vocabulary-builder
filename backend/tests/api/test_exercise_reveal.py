"""`reveal` e `hint` do exercício (RF-003, RF-006, RF-008, RF-010, RN-007, RN-008, RN-014)."""

import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, GapSentence, ReviewLog, Term, User
from app.application.languages.profile import add_language
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import (
    AudioStatus,
    make_audio_clip,
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_gap_sentence,
    make_term,
    make_term_distractors,
)
from tests.fakes.clock import FakeClock

SESSION = "/api/v1/review/session"
GAP_TEXT = "Don't give up now."
FRONT = "She gave up smoking."


def _reveal(card: Card) -> str:
    return f"/api/v1/cards/{card.id}/exercise/reveal"


async def _term(db: AsyncSession, user: User, text: str = "give up") -> Term:
    term = await make_term(db, user, text, occurrences=1, context_sentence=FRONT)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def _gap_card(db: AsyncSession, user: User, **gap: Any) -> tuple[Card, GapSentence]:
    term = await _term(db, user)
    card = await make_card_in_tier(db, term, 3)
    sentence = await make_gap_sentence(db, card, text=GAP_TEXT, parts=[[6, 13]], **gap)
    await make_audio_clip(db, user, GAP_TEXT, status=AudioStatus.READY)
    return card, sentence


def _gap_body(card: Card, gap: GapSentence, parts: list[str], hint: bool = False) -> dict[str, Any]:
    return {
        "kind": "gap",
        "version": card.version,
        "gap_sentence_id": str(gap.id),
        "parts": parts,
        "hint_used": hint,
    }


async def _counts(db: AsyncSession) -> tuple[int, list[Any]]:
    logs = await db.scalar(select(func.count()).select_from(ReviewLog))
    used = list(await db.scalars(select(GapSentence.used_at)))
    return logs or 0, used


async def _mc_card(db: AsyncSession, user: User) -> Card:
    term = await _term(db, user)
    card = await make_card(db, term)
    await make_term_distractors(db, term)
    return card


async def _correct_index(client: AsyncClient) -> int:
    options = (await client.get(SESSION)).json()["card"]["exercise"]["options"]
    return int(options.index("desistir"))


async def test_correct_choice_on_new_card_suggests_good(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _mc_card(db_session, user)
    correct = await _correct_index(auth_client)

    response = await auth_client.post(
        _reveal(card), json={"kind": "choice", "version": card.version, "choice_index": correct}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["correct_index"] == correct
    assert body["suggested_rating"] == "good"
    assert body["term"]["text"] == "give up"
    assert body["back"]["senses"]
    assert body["front"]["text"] == FRONT


async def test_wrong_choice_suggests_again(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _mc_card(db_session, user)
    wrong = (await _correct_index(auth_client) + 1) % 4

    response = await auth_client.post(
        _reveal(card), json={"kind": "choice", "version": card.version, "choice_index": wrong}
    )

    assert response.json()["suggested_rating"] == "again"


async def test_correct_choice_on_review_card_suggests_hard(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 1)
    await make_term_distractors(db_session, term)
    correct = await _correct_index(auth_client)

    response = await auth_client.post(
        _reveal(card), json={"kind": "choice", "version": card.version, "choice_index": correct}
    )

    assert response.json()["suggested_rating"] == "hard"


async def test_exact_gap_answer_is_correct_with_expected_parts_and_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user, sense_index=1)

    response = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["give up"]))

    body = response.json()
    assert response.status_code == 200
    assert body["result"] == "correct"
    assert body["suggested_rating"] == "good"
    assert body["expected_parts"] == ["give up"]
    assert body["gap_audio"]["status"] == "ready"
    assert body["front"] is None
    assert body["back"]["highlighted_sense"] == 1
    assert body["back"]["sentence_translation"] is None


async def test_gap_with_hint_suggests_hard(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(
        _reveal(card), json=_gap_body(card, gap, ["give up"], hint=True)
    )

    assert response.json()["suggested_rating"] == "hard"


async def test_gap_other_form_is_close_form(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["giving up"]))

    assert response.json()["result"] == "close_form"
    assert response.json()["suggested_rating"] == "hard"


async def test_gap_typo_is_close_typo(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["give op"]))

    assert response.json()["result"] == "close_typo"


async def test_gap_wrong_answer(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["quit"]))

    assert response.json()["result"] == "wrong"
    assert response.json()["suggested_rating"] == "again"


async def test_korean_gap_uses_dictionary_form_and_rejects_romanization(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    await add_language(db_session, fake_clock, user.id, Language.KO, CefrLevel.B1)
    term = await make_term(
        db_session,
        user,
        "포기하다",
        language=Language.KO,
        occurrences=1,
        context_sentence="포기했어요.",
    )
    term.status = TermStatus.READY
    await make_enrichment(db_session, term, canonical="포기하다")
    card = await make_card_in_tier(db_session, term, 3)
    text = "절대 포기했어요."
    gap = await make_gap_sentence(db_session, card, text=text, parts=[[3, 8]], other_forms=[])
    await make_audio_clip(
        db_session, user, text, voice="ko-KR-Chirp3-HD-Achernar", status=AudioStatus.READY
    )

    dictionary = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["포기하다"]))
    romanized = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["pogihada"]))

    assert dictionary.json()["result"] == "close_form"
    assert romanized.json()["result"] == "wrong"


async def test_wrong_number_of_parts_is_422(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["give", "up"]))

    assert response.status_code == 422


async def test_part_over_100_characters_is_422(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["x" * 101]))

    assert response.status_code == 422


async def test_listening_reveals_term_front_and_back(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 2)
    await make_audio_clip(db_session, user, FRONT, status=AudioStatus.READY)

    response = await auth_client.post(
        _reveal(card), json={"kind": "listening", "version": card.version}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["term"]["text"] == "give up"
    assert body["front"]["text"] == FRONT
    assert body["back"]["senses"]


async def test_switch_from_listening_returns_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card_in_tier(db_session, term, 2)
    await make_audio_clip(db_session, user, FRONT, status=AudioStatus.READY)

    response = await auth_client.post(
        _reveal(card), json={"kind": "switch", "version": card.version}
    )

    assert response.status_code == 200
    assert response.json()["front"]["text"] == FRONT


async def test_switch_from_gap_returns_recognition(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, _ = await _gap_card(db_session, user)

    response = await auth_client.post(
        _reveal(card), json={"kind": "switch", "version": card.version}
    )

    assert response.status_code == 200
    assert response.json()["term"]["text"] == "give up"
    assert response.json()["front"]["text"] == FRONT


async def test_switch_from_multiple_choice(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _mc_card(db_session, user)

    response = await auth_client.post(_reveal(card), json={"kind": "switch", "version": 1})

    assert response.status_code == 200
    assert response.json()["correct_index"] is None


async def test_switch_on_recognition_card_is_exercise_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    card = await make_card(db_session, term)

    response = await auth_client.post(
        _reveal(card), json={"kind": "switch", "version": card.version}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "exercise_stale"


async def test_kind_different_from_current_exercise_is_exercise_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card = await _mc_card(db_session, user)

    response = await auth_client.post(
        _reveal(card), json={"kind": "listening", "version": card.version}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "exercise_stale"


async def test_other_gap_sentence_id_is_exercise_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)
    body = _gap_body(card, gap, ["give up"]) | {"gap_sentence_id": str(uuid.uuid4())}

    response = await auth_client.post(_reveal(card), json=body)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "exercise_stale"


async def test_old_version_and_suspended_card_are_card_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)
    stale = _gap_body(card, gap, ["give up"]) | {"version": card.version + 1}

    old = await auth_client.post(_reveal(card), json=stale)
    card.suspended = True
    await db_session.flush()
    suspended = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["give up"]))

    assert old.status_code == suspended.status_code == 409
    assert old.json()["detail"]["code"] == suspended.json()["detail"]["code"] == "card_stale"


async def test_hint_returns_masks(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)

    response = await auth_client.post(
        f"/api/v1/cards/{card.id}/exercise/hint",
        json={"version": card.version, "gap_sentence_id": str(gap.id)},
    )

    assert response.status_code == 200
    assert response.json() == {"hints": ["g___ __"]}


async def test_hint_for_other_gap_is_exercise_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, _ = await _gap_card(db_session, user)

    response = await auth_client.post(
        f"/api/v1/cards/{card.id}/exercise/hint",
        json={"version": card.version, "gap_sentence_id": str(uuid.uuid4())},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "exercise_stale"


async def test_reveal_and_hint_write_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    card, gap = await _gap_card(db_session, user)
    before = await _counts(db_session)

    revealed = await auth_client.post(_reveal(card), json=_gap_body(card, gap, ["give up"]))
    hinted = await auth_client.post(
        f"/api/v1/cards/{card.id}/exercise/hint",
        json={"version": card.version, "gap_sentence_id": str(gap.id)},
    )

    assert (revealed.status_code, hinted.status_code) == (200, 200)
    assert await _counts(db_session) == before
