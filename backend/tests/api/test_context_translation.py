"""Tradução da frase de contexto no verso, no detalhe e na edição (RF-003, RF-005, RF-006)."""

import json
import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, Occurrence, OccurrenceTranslation, Term, User
from app.domain.exercises import MaterialStatus
from app.domain.terms import TermStatus
from tests.factories import (
    AudioStatus,
    make_audio_clip,
    make_card,
    make_card_in_tier,
    make_enrichment,
    make_occurrence_translation,
    make_term,
    make_term_distractors,
)

SESSION = "/api/v1/review/session"
TERMS = "/api/v1/terms"
SENTENCE = "She gave up smoking."
TRANSLATION = "Ela parou de fumar."


async def _translated_term(
    db: AsyncSession, user: User, translation: str = TRANSLATION
) -> tuple[Term, Occurrence]:
    term = await make_term(db, user, "give up", occurrences=1, context_sentence=SENTENCE)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    occurrence = (await db.scalars(select(Occurrence).where(Occurrence.term_id == term.id))).one()
    await make_occurrence_translation(
        db, occurrence, status=MaterialStatus.READY, translation_pt=translation
    )
    return term, occurrence


async def _rows(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(OccurrenceTranslation)) or 0


async def _detail(client: AsyncClient, term_id: uuid.UUID) -> list[dict[str, Any]]:
    response = await client.get(f"{TERMS}/{term_id}")
    assert response.status_code == 200
    occurrences: list[dict[str, Any]] = response.json()["occurrences"]
    return occurrences


def _dump(body: Any) -> str:
    return json.dumps(body, ensure_ascii=False)


async def _reveal(client: AsyncClient, card: Card, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(
        f"/api/v1/cards/{card.id}/exercise/reveal", json={"version": card.version} | body
    )
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


async def test_recognition_back_has_the_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _translated_term(db_session, user)
    await make_card(db_session, term)

    exercise = (await auth_client.get(SESSION)).json()["card"]["exercise"]

    assert exercise["type"] == "recognition"
    assert exercise["back"]["sentence_translation"] == TRANSLATION


async def test_multiple_choice_session_only_reveals_the_translation_on_reveal(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _translated_term(db_session, user)
    card = await make_card(db_session, term)
    await make_term_distractors(db_session, term)

    session = (await auth_client.get(SESSION)).json()

    assert session["card"]["exercise"]["type"] == "multiple_choice"
    assert TRANSLATION not in _dump(session)
    revealed = await _reveal(auth_client, card, {"kind": "choice", "choice_index": 0})
    assert revealed["back"]["sentence_translation"] == TRANSLATION


async def test_listening_session_only_reveals_the_translation_on_reveal(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _translated_term(db_session, user)
    card = await make_card_in_tier(db_session, term, 2)
    await make_audio_clip(db_session, user, SENTENCE, status=AudioStatus.READY)

    session = (await auth_client.get(SESSION)).json()

    assert session["card"]["exercise"]["type"] == "listening"
    assert TRANSLATION not in _dump(session)
    revealed = await _reveal(auth_client, card, {"kind": "listening"})
    assert revealed["back"]["sentence_translation"] == TRANSLATION


async def test_detail_has_the_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _translated_term(db_session, user)

    [occurrence] = await _detail(auth_client, term.id)

    assert occurrence["context_translation"] == TRANSLATION


async def test_translation_equal_to_the_sentence_is_hidden(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, _ = await _translated_term(db_session, user, translation="she gave up  smoking.")
    await make_card(db_session, term)

    [occurrence] = await _detail(auth_client, term.id)
    exercise = (await auth_client.get(SESSION)).json()["card"]["exercise"]

    assert occurrence["context_translation"] is None
    assert exercise["back"]["sentence_translation"] is None
    assert await _rows(db_session) == 1


@pytest.mark.parametrize("sentence", ["He gave up.", None])
async def test_changing_or_removing_the_sentence_drops_the_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, sentence: str | None
) -> None:
    term, occurrence = await _translated_term(db_session, user)

    response = await auth_client.put(
        f"{TERMS}/{term.id}/occurrences/{occurrence.id}", json={"context_sentence": sentence}
    )

    assert response.status_code == 200
    assert response.json()["context_translation"] is None
    assert await _rows(db_session) == 0


async def test_editing_only_the_url_keeps_the_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term, occurrence = await _translated_term(db_session, user)

    response = await auth_client.put(
        f"{TERMS}/{term.id}/occurrences/{occurrence.id}",
        json={"context_sentence": SENTENCE, "source_url": "https://example.com/a"},
    )

    assert response.json()["context_translation"] == TRANSLATION
    assert await _rows(db_session) == 1


async def test_merge_takes_the_translation_along(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    absorbed, _ = await _translated_term(db_session, user)
    target = await make_term(db_session, user, "give it up", occurrences=1)
    target.status = TermStatus.READY
    await make_enrichment(db_session, target)
    absorbed.merge_target_id = target.id
    await db_session.flush()

    response = await auth_client.post(
        f"{TERMS}/{absorbed.id}/merge",
        json={"target_id": str(target.id), "target_text": target.text},
    )

    assert response.status_code == 200
    assert TRANSLATION in [o["context_translation"] for o in response.json()["occurrences"]]


async def test_another_user_cannot_read_or_drop_the_translation(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    term, occurrence = await _translated_term(db_session, other_user)

    detail = await auth_client.get(f"{TERMS}/{term.id}")
    edit = await auth_client.put(
        f"{TERMS}/{term.id}/occurrences/{occurrence.id}", json={"context_sentence": "x"}
    )

    assert (detail.status_code, edit.status_code) == (404, 404)
    assert await _rows(db_session) == 1
