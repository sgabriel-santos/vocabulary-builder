"""Gatilhos de (re)processamento nos endpoints da E1 (RF-001, RF-003, RN-007, RN-010, RN-011)."""

import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, TermEnrichment, User
from app.domain.terms import TermStatus
from tests.factories import DEFAULT_CREATED_AT, make_term
from tests.fakes.clock import FakeClock

TERMS = "/api/v1/terms"
QUEUED_BEFORE = DEFAULT_CREATED_AT - timedelta(days=1)


async def _reload(db: AsyncSession, term_id: uuid.UUID | str) -> Term:
    term = await db.scalar(
        select(Term)
        .where(Term.id == uuid.UUID(str(term_id)))
        .execution_options(populate_existing=True)
    )
    assert term is not None
    return term


async def _term(
    db: AsyncSession,
    user: User,
    text: str = "give up",
    *,
    status: TermStatus = TermStatus.READY,
    edited: bool | None = None,
) -> Term:
    """Termo no estado pedido; `edited` não nulo cria um enriquecimento com essa marca."""
    term = await make_term(db, user, text, occurrences=1)
    term.status = status
    term.queued_at = QUEUED_BEFORE
    if edited is not None:
        db.add(
            TermEnrichment(
                term_id=term.id,
                payload={},
                provider="fake",
                model="fake-model",
                prompt_version="enrich_term.v1",
                edited_by_user=edited,
            )
        )
    await db.flush()
    return term


async def test_new_capture_enters_queue(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    response = await auth_client.post(TERMS, json={"term": "give up"})

    assert response.status_code == 201
    term = await _reload(db_session, response.json()["term"]["id"])
    assert (term.status, term.queued_at) == (TermStatus.PENDING, fake_clock.now())


@pytest.mark.parametrize(
    ("status", "edited"),
    [
        (TermStatus.READY, False),
        (TermStatus.READY, None),
        (TermStatus.FAILED, None),
        (TermStatus.FAILED, True),
        (TermStatus.UNRECOGNIZED, None),
    ],
)
async def test_recapture_requeues_term(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    status: TermStatus,
    edited: bool | None,
) -> None:
    term = await _term(db_session, user, status=status, edited=edited)

    response = await auth_client.post(TERMS, json={"term": "give up"})

    assert response.json()["created"] is False
    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.PENDING, fake_clock.now())
    assert term.new_context_pending is False


async def test_recapture_of_edited_ready_term_only_flags_new_context(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, edited=True)

    await auth_client.post(TERMS, json={"term": "give up", "context_sentence": "I gave up."})

    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.READY, QUEUED_BEFORE)
    assert term.new_context_pending is True


async def test_recapture_during_enrichment_requests_one_more_run(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, status=TermStatus.ENRICHING)

    await auth_client.post(TERMS, json={"term": "give up"})

    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.ENRICHING, QUEUED_BEFORE)
    assert term.reprocess_requested is True


async def test_recapture_of_pending_term_keeps_queue_position(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, status=TermStatus.PENDING)

    await auth_client.post(TERMS, json={"term": "give up"})

    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.PENDING, QUEUED_BEFORE)
    assert term.reprocess_requested is False


async def test_bulk_queues_new_terms_with_the_same_timestamp(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    response = await auth_client.post(f"{TERMS}/bulk", json={"text": "give up\nlook after"})

    assert response.status_code == 200
    terms = list(await db_session.scalars(select(Term).where(Term.user_id == user.id)))
    assert {(t.status, t.queued_at) for t in terms} == {(TermStatus.PENDING, fake_clock.now())}


async def test_bulk_triggers_existing_term_once(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    fake_clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.application.terms import bulk_import

    term = await _term(db_session, user)
    calls: list[uuid.UUID] = []
    real = bulk_import.request_processing

    async def spy(db: AsyncSession, t: Term, *args: object) -> object:
        calls.append(t.id)
        return await real(db, t, *args)  # type: ignore[arg-type]

    monkeypatch.setattr(bulk_import, "request_processing", spy)

    response = await auth_client.post(f"{TERMS}/bulk", json={"text": "\n".join(["give up"] * 50)})

    assert response.status_code == 200
    assert calls == [term.id]
    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.PENDING, fake_clock.now())


async def test_bulk_flags_edited_ready_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, edited=True)

    await auth_client.post(f"{TERMS}/bulk", json={"text": "give up\nlook after"})

    term = await _reload(db_session, term.id)
    assert term.status == TermStatus.READY
    assert term.new_context_pending is True


async def test_editing_text_confirms_it_and_requeues(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term = await _term(db_session, user)
    target = await _term(db_session, user, "give in")
    term.spelling_corrected_from = "giv up"
    term.merge_target_id = target.id
    await db_session.flush()

    response = await auth_client.patch(f"{TERMS}/{term.id}", json={"term": "give out"})

    assert response.status_code == 200
    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.PENDING, fake_clock.now())
    assert term.text_confirmed is True
    assert term.spelling_corrected_from is None
    assert term.merge_target_id is None


async def test_editing_text_of_edited_ready_term_only_flags_new_context(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, edited=True)

    await auth_client.patch(f"{TERMS}/{term.id}", json={"term": "give out"})

    term = await _reload(db_session, term.id)
    assert term.status == TermStatus.READY
    assert (term.text_confirmed, term.new_context_pending) == (True, True)


async def test_editing_text_of_unrecognized_term_does_not_confirm_it(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    term = await _term(db_session, user, "recieve", status=TermStatus.UNRECOGNIZED)
    term.text_confirmed = True
    await db_session.flush()

    await auth_client.patch(f"{TERMS}/{term.id}", json={"term": "recieved"})

    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at) == (TermStatus.PENDING, fake_clock.now())
    assert term.text_confirmed is False


async def test_changing_only_display_text_triggers_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)

    response = await auth_client.patch(f"{TERMS}/{term.id}", json={"term": "Give Up"})

    assert response.status_code == 200
    term = await _reload(db_session, term.id)
    assert term.text == "Give Up"
    assert (term.status, term.queued_at, term.text_confirmed) == (
        TermStatus.READY,
        QUEUED_BEFORE,
        False,
    )


async def test_editing_only_notes_triggers_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)

    await auth_client.patch(f"{TERMS}/{term.id}", json={"notes": "desistir"})

    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at, term.text_confirmed) == (
        TermStatus.READY,
        QUEUED_BEFORE,
        False,
    )


async def test_editing_or_deleting_occurrence_triggers_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user)
    occurrence = await db_session.scalar(select(Occurrence).where(Occurrence.term_id == term.id))
    assert occurrence is not None
    url = f"{TERMS}/{term.id}/occurrences/{occurrence.id}"

    edit = await auth_client.put(url, json={"context_sentence": "I gave up."})
    delete = await auth_client.delete(url)

    assert (edit.status_code, delete.status_code) == (200, 204)
    term = await _reload(db_session, term.id)
    assert (term.status, term.queued_at, term.new_context_pending) == (
        TermStatus.READY,
        QUEUED_BEFORE,
        False,
    )
