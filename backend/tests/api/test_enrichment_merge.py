"""Fusão proposta pela IA e "manter separados" (RF-009 a RF-011, RN-006, RN-007, RN-017)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, ExampleSentence, Occurrence, ReviewLog, Term, User
from app.application.enrichment import merge as merge_module
from app.application.enrichment.process import ProcessingConfig, claim_next, run_processing
from app.domain.enrichment import SentenceOrigin
from app.domain.review import Phase
from app.domain.terms import NOTES_MAX, TermOrigin, TermStatus
from tests.factories import make_card, make_enrichment, make_review_log, make_term
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider, enrichment_result

TERMS = "/api/v1/terms"
TARGET_CREATED_AT = datetime(2025, 6, 1, 12, tzinfo=UTC)


async def _pair(
    db: AsyncSession,
    user: User,
    *,
    target_status: TermStatus = TermStatus.READY,
    target_edited: bool = False,
    absorbed_notes: str | None = "do absorvido",
    target_notes: str | None = "do alvo",
) -> tuple[Term, Term]:
    """`gave up` (absorvido) com proposta de fusão para `give up` (alvo)."""
    target = await make_term(
        db,
        user,
        "give up",
        notes=target_notes,
        origin=TermOrigin.BULK_IMPORT,
        created_at=TARGET_CREATED_AT,
        occurrences=1,
    )
    target.status = target_status
    target.queued_at = TARGET_CREATED_AT
    await make_enrichment(db, target, edited=target_edited)
    absorbed = await make_term(
        db, user, "gave up", notes=absorbed_notes, occurrences=2, context_sentence="I gave up."
    )
    absorbed.status = TermStatus.READY
    absorbed.merge_target_id = target.id
    await make_enrichment(db, absorbed, canonical="give up")
    db.add_all(
        [
            ExampleSentence(term_id=absorbed.id, text="Mine.", origin=SentenceOrigin.USER_WRITTEN),
            ExampleSentence(
                term_id=absorbed.id, text="AI.", origin=SentenceOrigin.AI_GENERATED, position=0
            ),
        ]
    )
    await db.execute(
        Occurrence.__table__.update().where(Occurrence.term_id == absorbed.id).values(sense_index=0)
    )
    await db.flush()
    return absorbed, target


async def _reload(db: AsyncSession, term_id: uuid.UUID) -> Term | None:
    return await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )


def _merge(absorbed: Term, target: Term, **overrides: Any) -> dict[str, Any]:
    return {"target_id": str(target.id), "target_text": target.text} | overrides


async def test_merge_moves_everything_to_target_and_requeues_it(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    absorbed, target = await _pair(db_session, user, target_edited=True)
    absorbed_id, target_id = absorbed.id, target.id

    response = await auth_client.post(f"{TERMS}/{absorbed_id}/merge", json=_merge(absorbed, target))

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["text"], body["status"]) == (str(target_id), "give up", "pending")
    assert body["notes"] == "do alvo\n\ndo absorvido"
    assert len(body["occurrences"]) == 3
    assert all(o["sense_index"] is None for o in body["occurrences"])
    assert [(s["text"], s["origin"]) for s in body["sentences"]] == [("Mine.", "user_written")]
    stored = await _reload(db_session, target_id)
    assert stored is not None
    assert (stored.text, stored.origin, stored.created_at) == (
        "give up",
        TermOrigin.BULK_IMPORT,
        TARGET_CREATED_AT,
    )
    assert stored.queued_at == fake_clock.now()
    assert (await auth_client.get(f"{TERMS}/{absorbed_id}")).status_code == 404


async def test_merge_keeps_the_intended_meaning_of_the_occurrences(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    absorbed, target = await _pair(db_session, user)
    await db_session.execute(
        Occurrence.__table__.update()
        .where(Occurrence.term_id == absorbed.id)
        .values(source_text_pt="desistir", source_distinction_pt="De um plano")
    )

    response = await auth_client.post(f"{TERMS}/{absorbed.id}/merge", json=_merge(absorbed, target))

    assert response.status_code == 200
    moved = [
        (o["source_text_pt"], o["source_distinction_pt"])
        for o in response.json()["occurrences"]
        if o["source_text_pt"]
    ]
    assert moved == [("desistir", "De um plano")] * 2

    claimed = await claim_next(db_session, fake_clock.now())
    assert claimed is not None
    request = claimed.prompt.request
    numbers = (*request.occurrence_numbers, *request.intent_numbers)
    llm = FakeLLMProvider(
        [
            enrichment_result(
                "give up", occurrence_senses=[{"occurrence": n, "sense": 2} for n in numbers]
            )
        ]
    )
    config = ProcessingConfig(Decimal(0), Decimal(0), retry_base_seconds=0)
    assert await run_processing(db_session, claimed, llm, fake_clock, config) == "ready"

    senses = await db_session.scalars(
        select(Occurrence.sense_index).where(
            Occurrence.term_id == target.id, Occurrence.source_text_pt.is_not(None)
        )
    )
    assert list(senses) == [1, 1]


async def test_merge_into_enriching_target_requests_one_more_run(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    absorbed, target = await _pair(db_session, user, target_status=TermStatus.ENRICHING)

    await auth_client.post(f"{TERMS}/{absorbed.id}/merge", json=_merge(absorbed, target))

    stored = await _reload(db_session, target.id)
    assert stored is not None
    assert (stored.status, stored.reprocess_requested) == (TermStatus.ENRICHING, True)


@pytest.mark.parametrize("change", ["target_deleted", "target_renamed", "other_target"])
async def test_stale_proposal_is_refused(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, change: str
) -> None:
    absorbed, target = await _pair(db_session, user)
    body = _merge(absorbed, target)
    if change == "target_deleted":
        await auth_client.delete(f"{TERMS}/{target.id}")
    elif change == "target_renamed":
        await auth_client.patch(f"{TERMS}/{target.id}", json={"term": "give out"})
    else:
        other = await make_term(db_session, user, "give in")
        body = _merge(absorbed, other)

    response = await auth_client.post(f"{TERMS}/{absorbed.id}/merge", json=body)

    if change == "target_deleted":
        # Excluir o alvo descarta a proposta (ON DELETE SET NULL).
        assert response.json() == {"detail": {"code": "no_merge_proposal"}}
    else:
        assert response.json() == {"detail": {"code": "merge_stale"}}
    assert response.status_code == 409
    assert await _reload(db_session, absorbed.id) is not None


async def test_notes_overflow_changes_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    half = "x" * (NOTES_MAX // 2)
    absorbed, target = await _pair(db_session, user, absorbed_notes=half, target_notes=half)

    response = await auth_client.post(f"{TERMS}/{absorbed.id}/merge", json=_merge(absorbed, target))

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "notes_overflow"
    assert await _reload(db_session, absorbed.id) is not None


async def test_failure_midway_rolls_everything_back(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    absorbed, target = await _pair(db_session, user)
    absorbed_id, target_id = absorbed.id, target.id
    body = _merge(absorbed, target)
    # Commit real do cenário: o rollback da fusão não pode desfazê-lo.
    await db_session.commit()

    async def boom(*_: Any, **__: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(merge_module, "request_processing", boom)

    with pytest.raises(RuntimeError):
        await auth_client.post(f"{TERMS}/{absorbed_id}/merge", json=body)

    assert await _reload(db_session, absorbed_id) is not None
    occurrences = await db_session.scalars(
        select(Occurrence.term_id).where(Occurrence.term_id.in_([absorbed_id, target_id]))
    )
    assert sorted(str(t) for t in occurrences) == sorted([str(absorbed_id)] * 2 + [str(target_id)])
    stored_target = await _reload(db_session, target_id)
    assert stored_target is not None and stored_target.notes == "do alvo"


async def test_dismiss_clears_proposal_and_confirms_text(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    absorbed, _ = await _pair(db_session, user)

    response = await auth_client.post(f"{TERMS}/{absorbed.id}/merge/dismiss")

    assert response.status_code == 200
    assert (response.json()["merge_proposal"], response.json()["text_confirmed"]) == (None, True)


async def test_dismiss_or_merge_without_proposal_is_a_conflict(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")
    other = await make_term(db_session, user, "give in")

    dismiss = await auth_client.post(f"{TERMS}/{term.id}/merge/dismiss")
    merge = await auth_client.post(f"{TERMS}/{term.id}/merge", json=_merge(term, other))

    for response in (dismiss, merge):
        assert (response.status_code, response.json()) == (
            409,
            {"detail": {"code": "no_merge_proposal"}},
        )


async def test_merge_with_other_users_terms_is_not_found(
    auth_client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    absorbed, target = await _pair(db_session, other_user)

    merge = await auth_client.post(f"{TERMS}/{absorbed.id}/merge", json=_merge(absorbed, target))
    dismiss = await auth_client.post(f"{TERMS}/{absorbed.id}/merge/dismiss")

    assert (merge.status_code, dismiss.status_code) == (404, 404)


async def test_merge_into_term_of_another_user_is_stale(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    absorbed, _ = await _pair(db_session, user)
    foreign = await make_term(db_session, other_user, "give up")
    absorbed.merge_target_id = foreign.id
    await db_session.flush()

    response = await auth_client.post(
        f"{TERMS}/{absorbed.id}/merge",
        json={"target_id": str(foreign.id), "target_text": "give up"},
    )

    assert (response.status_code, response.json()) == (409, {"detail": {"code": "merge_stale"}})


async def test_merge_keeps_target_card_and_drops_absorbed_card_with_logs(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    """RN-018: o sobrevivente mantém o progresso; o absorvido perde cartão e histórico."""
    absorbed, target = await _pair(db_session, user)
    now = fake_clock.now()
    target_card = await make_card(
        db_session, target, phase=Phase.REVIEW, step=None, stability=12.0, difficulty=5.0,
        reps=4, lapses=1, due_at=now, last_review_at=now, version=5,
    )  # fmt: skip
    absorbed_card = await make_card(db_session, absorbed, reps=1, phase=Phase.LEARNING)
    await make_review_log(db_session, target_card, now)
    await make_review_log(db_session, absorbed_card, now, was_new=True)
    target_card_id, absorbed_card_id = target_card.id, absorbed_card.id

    response = await auth_client.post(f"{TERMS}/{absorbed.id}/merge", json=_merge(absorbed, target))

    assert response.status_code == 200
    review = response.json()["review"]
    assert (review["card_id"], review["version"], review["lapses"]) == (str(target_card_id), 5, 1)
    stored = await db_session.scalar(
        select(Card).where(Card.id == target_card_id).execution_options(populate_existing=True)
    )
    assert stored is not None
    assert (stored.reps, stored.stability) == (4, 12.0)
    assert await db_session.scalar(select(Card).where(Card.id == absorbed_card_id)) is None
    logs = await db_session.scalars(select(ReviewLog.card_id))
    assert list(logs) == [target_card_id]
    cards = await db_session.scalar(select(func.count()).select_from(Card))
    assert cards == 1
