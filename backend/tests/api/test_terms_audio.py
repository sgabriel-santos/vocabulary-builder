"""`AudioRef` no detalhe do termo (RF-005, RF-006)."""

import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ExampleSentence, Occurrence, Term, User
from app.domain.audio import AudioStatus
from app.domain.enrichment import SentenceOrigin
from app.domain.terms import TermStatus
from tests.factories import make_audio_clip, make_enrichment, make_term

TERMS = "/api/v1/terms"


async def _enriched(db: AsyncSession, user: User, text: str, *, context: str | None) -> Term:
    term = await make_term(db, user, text, occurrences=1, context_sentence=context)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def _sentence(
    db: AsyncSession,
    term: Term,
    text: str,
    origin: SentenceOrigin = SentenceOrigin.AI_GENERATED,
) -> ExampleSentence:
    row = ExampleSentence(term_id=term.id, text=text, origin=origin)
    db.add(row)
    await db.flush()
    return row


def _ref(status: str, clip_id: uuid.UUID | None) -> dict[str, str | None]:
    return {"status": status, "clip_id": str(clip_id) if clip_id else None}


async def test_detail_with_clips(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context="He gave up smoking.")
    await _sentence(db_session, term, "Never give up.")
    await _sentence(db_session, term, "I gave up.", SentenceOrigin.USER_WRITTEN)
    term_clip = await make_audio_clip(db_session, user, "give up", status=AudioStatus.READY)
    context_clip = await make_audio_clip(
        db_session, user, "He gave up smoking.", status=AudioStatus.FAILED
    )
    ai_clip = await make_audio_clip(db_session, user, "Never give up.", status=AudioStatus.PENDING)

    body = (await auth_client.get(f"{TERMS}/{term.id}")).json()

    assert body["audio"] == _ref("ready", term_clip.id)
    assert body["occurrences"][0]["context_audio"] == _ref("failed", context_clip.id)
    assert [s["audio"] for s in body["sentences"]] == [
        _ref("generating", ai_clip.id),
        _ref("generating", None),
    ]


async def test_detail_without_clips_shows_generating(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context="He gave up smoking.")

    body = (await auth_client.get(f"{TERMS}/{term.id}")).json()

    assert body["audio"] == _ref("generating", None)
    assert body["occurrences"][0]["context_audio"] == _ref("generating", None)


async def test_term_without_enrichment_has_no_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up", occurrences=1, context_sentence="Ctx.")
    await make_audio_clip(db_session, user, "give up", status=AudioStatus.READY)

    body = (await auth_client.get(f"{TERMS}/{term.id}")).json()

    assert body["audio"] is None
    assert body["occurrences"][0]["context_audio"] is None


async def test_occurrence_without_sentence_has_no_context_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context=None)

    body = (await auth_client.get(f"{TERMS}/{term.id}")).json()

    assert body["audio"] == _ref("generating", None)
    assert body["occurrences"][0]["context_audio"] is None


async def test_sentence_with_surrounding_spaces_finds_clip(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context="  He gave up smoking. ")
    await _sentence(db_session, term, " Never give up.\n")
    context_clip = await make_audio_clip(
        db_session, user, "He gave up smoking.", status=AudioStatus.READY
    )
    sentence_clip = await make_audio_clip(
        db_session, user, "Never give up.", status=AudioStatus.READY
    )

    body = (await auth_client.get(f"{TERMS}/{term.id}")).json()

    assert body["occurrences"][0]["context_audio"] == _ref("ready", context_clip.id)
    assert body["sentences"][0]["audio"] == _ref("ready", sentence_clip.id)


async def test_clip_of_other_user_is_not_used(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context=None)
    await make_audio_clip(db_session, other_user, "give up", status=AudioStatus.READY)

    body = (await auth_client.get(f"{TERMS}/{term.id}")).json()

    assert body["audio"] == _ref("generating", None)


async def test_sentence_writes_return_null_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context=None)
    await make_audio_clip(db_session, user, "Mine.", status=AudioStatus.READY)

    created = await auth_client.post(f"{TERMS}/{term.id}/sentences", json={"text": "Mine."})
    edited = await auth_client.patch(
        f"{TERMS}/{term.id}/sentences/{created.json()['id']}", json={"text": "Mine."}
    )

    assert (created.status_code, edited.status_code) == (201, 200)
    assert created.json()["audio"] is None
    assert edited.json()["audio"] is None


async def test_occurrence_update_returns_null_context_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context="Ctx.")
    occurrence_id = await db_session.scalar(
        select(Occurrence.id).where(Occurrence.term_id == term.id)
    )
    await make_audio_clip(db_session, user, "New ctx.", status=AudioStatus.READY)

    response = await auth_client.put(
        f"{TERMS}/{term.id}/occurrences/{occurrence_id}", json={"context_sentence": "New ctx."}
    )

    assert response.status_code == 200
    assert response.json()["context_audio"] is None


async def test_term_edit_response_includes_audio(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _enriched(db_session, user, "give up", context=None)
    clip = await make_audio_clip(db_session, user, "give up", status=AudioStatus.READY)

    response = await auth_client.patch(f"{TERMS}/{term.id}", json={"notes": "note"})

    assert response.status_code == 200
    assert response.json()["audio"] == _ref("ready", clip.id)
