"""Edição do enriquecimento e frases próprias (RF-007, RF-008)."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ExampleSentence, Term, TermEnrichment, User
from app.domain.enrichment import SentenceOrigin
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import make_enrichment, make_term

TERMS = "/api/v1/terms"


async def _enriched(
    db: AsyncSession, user: User, text: str = "give up", status: TermStatus = TermStatus.READY
) -> Term:
    term = await make_term(db, user, text)
    term.status = status
    await make_enrichment(db, term)
    await db.flush()
    return term


async def _ai_sentence(db: AsyncSession, term: Term) -> ExampleSentence:
    sentence = ExampleSentence(
        term_id=term.id, text="Don't give up.", origin=SentenceOrigin.AI_GENERATED, position=0
    )
    db.add(sentence)
    await db.flush()
    return sentence


async def _enrichment(db: AsyncSession, term_id: uuid.UUID) -> TermEnrichment:
    enrichment = await db.scalar(
        select(TermEnrichment)
        .where(TermEnrichment.term_id == term_id)
        .execution_options(populate_existing=True)
    )
    assert enrichment is not None
    return enrichment


def _edit_url(term_id: uuid.UUID) -> str:
    return f"{TERMS}/{term_id}/enrichment"


def _sentences_url(term_id: uuid.UUID, sentence_id: uuid.UUID | None = None) -> str:
    base = f"{TERMS}/{term_id}/sentences"
    return f"{base}/{sentence_id}" if sentence_id else base


# --- edição do enriquecimento (RF-007, seção 2.8.1) ---


async def test_edit_persists_fields_and_marks_manual_edits(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)

    response = await auth_client.patch(
        _edit_url(term.id),
        json={
            "senses": [{"index": 1, "definition": "  to quit a habit ", "translation_pt": "parar"}],
            "pronunciation": " /ɡɪv ʌp/ ",  # noqa: RUF001
            "term_type": "idiom",
            "register": "informal",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["enrichment"]["edited_by_user"] is True
    payload = body["enrichment"]["payload"]
    assert payload["senses"][1]["definition"] == "to quit a habit"
    assert payload["senses"][1]["translation_pt"] == "parar"
    assert payload["senses"][0]["definition"] == "to stop trying"
    assert (payload["pronunciation"], payload["term_type"], payload["register"]) == (
        "/ɡɪv ʌp/",  # noqa: RUF001
        "idiom",
        "informal",
    )
    stored = await _enrichment(db_session, term.id)
    assert stored.edited_by_user is True
    assert stored.payload["register"] == "informal"


async def test_edited_term_type_shows_in_the_list(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)

    await auth_client.patch(_edit_url(term.id), json={"term_type": "idiom"})

    [item] = (await auth_client.get(TERMS)).json()["items"]
    assert item["term_type"] == "idiom"


async def test_empty_ipa_is_allowed(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)

    response = await auth_client.patch(_edit_url(term.id), json={"pronunciation": "  "})

    assert response.json()["enrichment"]["payload"]["pronunciation"] == ""


async def test_edit_raises_the_enrichment_revision(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)
    before = term.enrichment_revision

    response = await auth_client.patch(_edit_url(term.id), json={"pronunciation": "/ɡɪv ʌp/"})  # noqa: RUF001

    assert response.status_code == 200
    await db_session.refresh(term)
    assert term.enrichment_revision == before + 1


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (
            {"senses": [{"index": 0, "definition": " "}]},
            {"code": "field_required", "field": "definition", "max": 300},
        ),
        (
            {"senses": [{"index": 0, "definition": "x" * 301}]},
            {"code": "too_long", "field": "definition", "max": 300},
        ),
        (
            {"senses": [{"index": 0, "translation_pt": ""}]},
            {"code": "field_required", "field": "translation_pt", "max": 200},
        ),
        (
            {"senses": [{"index": 0, "translation_pt": "x" * 201}]},
            {"code": "too_long", "field": "translation_pt", "max": 200},
        ),
        ({"pronunciation": "x" * 201}, {"code": "too_long", "field": "pronunciation", "max": 200}),
        (
            {"senses": [{"index": 2, "translation_pt": "x"}]},
            {"code": "invalid_sense", "field": "senses"},
        ),
    ],
)
async def test_edit_validation_errors_change_nothing(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    body: dict[str, Any],
    error: dict[str, Any],
) -> None:
    term = await _enriched(db_session, user)

    response = await auth_client.patch(_edit_url(term.id), json=body)

    assert response.status_code == 422
    assert response.json() == {"detail": error}
    assert (await _enrichment(db_session, term.id)).edited_by_user is False


@pytest.mark.parametrize("body", [{"term_type": "verb"}, {"register": "rude"}])
async def test_edit_rejects_invalid_enums(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, body: dict[str, Any]
) -> None:
    term = await _enriched(db_session, user)

    assert (await auth_client.patch(_edit_url(term.id), json=body)).status_code == 422


async def test_phrasal_verb_on_korean_term_is_a_422(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "학교", language=Language.KO)
    term.status = TermStatus.READY
    await make_enrichment(db_session, term)
    await db_session.flush()

    response = await auth_client.patch(_edit_url(term.id), json={"term_type": "phrasal_verb"})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_term_type"


async def test_edit_without_enrichment_is_a_conflict(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")

    response = await auth_client.patch(_edit_url(term.id), json={"ipa": "/x/"})

    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "no_enrichment"}}


async def test_edit_is_allowed_while_enriching(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, status=TermStatus.ENRICHING)

    response = await auth_client.patch(_edit_url(term.id), json={"ipa": "/x/"})

    assert response.status_code == 200


async def test_edit_of_other_users_term_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    term = await _enriched(db_session, other_user)

    response = await auth_client.patch(_edit_url(term.id), json={"ipa": "/x/"})

    assert response.status_code == 404


# --- frases (RF-008, seção 2.8.2) ---


async def test_add_user_sentence_with_and_without_translation(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)

    with_translation = await auth_client.post(
        _sentences_url(term.id), json={"text": "  I gave up. ", "translation_pt": " Desisti. "}
    )
    without = await auth_client.post(
        _sentences_url(term.id), json={"text": "Never give up.", "translation_pt": "  "}
    )

    assert with_translation.status_code == 201
    body = with_translation.json()
    assert (body["text"], body["translation_pt"], body["origin"]) == (
        "I gave up.",
        "Desisti.",
        "user_written",
    )
    assert without.json()["translation_pt"] is None
    detail = (await auth_client.get(f"{TERMS}/{term.id}")).json()
    assert [s["text"] for s in detail["sentences"]] == ["I gave up.", "Never give up."]


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"text": "  "}, {"code": "sentence_required", "field": "text", "max": 300}),
        ({"text": "x" * 301}, {"code": "too_long", "field": "text", "max": 300}),
        (
            {"text": "ok", "translation_pt": "x" * 301},
            {"code": "too_long", "field": "translation_pt", "max": 300},
        ),
    ],
)
async def test_sentence_validation_errors(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    body: dict[str, Any],
    error: dict[str, Any],
) -> None:
    term = await _enriched(db_session, user)

    response = await auth_client.post(_sentences_url(term.id), json=body)

    assert response.status_code == 422
    assert response.json() == {"detail": error}


async def test_add_sentence_without_enrichment_is_a_conflict(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")

    response = await auth_client.post(_sentences_url(term.id), json={"text": "I gave up."})

    assert (response.status_code, response.json()) == (409, {"detail": {"code": "no_enrichment"}})


async def test_edit_and_delete_user_sentence(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)
    created = (await auth_client.post(_sentences_url(term.id), json={"text": "I gave up."})).json()
    url = _sentences_url(term.id, created["id"])

    edited = await auth_client.patch(url, json={"text": "We gave up.", "translation_pt": "Nós"})
    deleted = await auth_client.delete(url)

    assert edited.status_code == 200
    assert (edited.json()["text"], edited.json()["translation_pt"]) == ("We gave up.", "Nós")
    assert deleted.status_code == 204
    assert (await auth_client.get(f"{TERMS}/{term.id}")).json()["sentences"] == []


async def test_ai_sentence_can_be_deleted_but_not_edited(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user)
    sentence = await _ai_sentence(db_session, term)
    url = _sentences_url(term.id, sentence.id)

    edited = await auth_client.patch(url, json={"text": "Changed."})
    deleted = await auth_client.delete(url)

    assert (edited.status_code, edited.json()) == (
        409,
        {"detail": {"code": "sentence_not_editable"}},
    )
    assert deleted.status_code == 204


async def test_sentence_of_another_term_or_user_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    term = await _enriched(db_session, user)
    other_term = await _enriched(db_session, user, "look after")
    foreign = await _enriched(db_session, other_user, "give up")
    sentence = await _ai_sentence(db_session, other_term)
    foreign_sentence = await _ai_sentence(db_session, foreign)

    wrong_term = await auth_client.delete(_sentences_url(term.id, sentence.id))
    wrong_user = await auth_client.delete(_sentences_url(foreign.id, foreign_sentence.id))

    assert (wrong_term.status_code, wrong_term.json()) == (
        404,
        {"detail": {"code": "sentence_not_found"}},
    )
    assert wrong_user.status_code == 404
