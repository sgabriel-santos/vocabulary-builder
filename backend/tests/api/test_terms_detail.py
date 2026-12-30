import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ExampleSentence, Occurrence, Term, User
from app.application.terms import update_term as update_term_module
from app.domain.enrichment import SentenceOrigin
from app.domain.terms import NOTES_MAX, TERM_MAX, TermStatus
from tests.factories import (
    evaluation_payload,
    make_enrichment,
    make_practice_attempt,
    make_practice_round,
    make_service_limits,
    make_term,
)

TERMS = "/api/v1/terms"
T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)


def _url(term_id: uuid.UUID | str) -> str:
    return f"{TERMS}/{term_id}"


async def _stored(db: AsyncSession, term_id: uuid.UUID) -> Term | None:
    return await db.scalar(
        select(Term).where(Term.id == term_id).execution_options(populate_existing=True)
    )


async def _occurrence_count(db: AsyncSession, term_id: uuid.UUID) -> int:
    query = select(func.count()).select_from(Occurrence).where(Occurrence.term_id == term_id)
    return await db.scalar(query) or 0


# --- detalhe (RF-010) ---


async def test_detail_lists_occurrences_newest_first(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(
        db_session,
        user,
        "give up",
        notes="line 1\nline 2",
        created_at=T0,
        occurrences=[T0 + timedelta(days=1), T0 + timedelta(days=3), T0 + timedelta(days=2)],
        context_sentence="Never give up.",
    )

    response = await auth_client.get(_url(term.id))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(term.id)
    assert (body["text"], body["notes"]) == ("give up", "line 1\nline 2")
    assert body["created_at"] == "2026-01-01T12:00:00Z"
    assert [o["captured_at"][:10] for o in body["occurrences"]] == [
        "2026-01-04",
        "2026-01-03",
        "2026-01-02",
    ]
    assert body["occurrences"][0] == {
        "id": body["occurrences"][0]["id"],
        "original_text": "give up",
        "context_sentence": "Never give up.",
        "source_url": None,
        "source_timestamp_seconds": None,
        "captured_at": "2026-01-04T12:00:00Z",
        "sense_index": None,
        "context_audio": None,
        "context_translation": None,
        "source_text_pt": None,
        "source_distinction_pt": None,
    }


async def test_detail_shows_the_portuguese_capture(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(
        db_session,
        user,
        "sleeve",
        occurrences=1,
        source_text_pt="manga",
        source_distinction_pt="A parte da roupa",
    )

    (occurrence,) = (await auth_client.get(_url(term.id))).json()["occurrences"]

    assert (occurrence["source_text_pt"], occurrence["source_distinction_pt"]) == (
        "manga",
        "A parte da roupa",
    )


async def test_detail_of_term_without_occurrences(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "lonely")

    response = await auth_client.get(_url(term.id))

    assert response.status_code == 200
    assert response.json()["occurrences"] == []
    assert response.json()["notes"] is None


# --- edição (RF-011, RN-008) ---


async def test_edit_text_recalculates_normalized(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up", notes="keep me")

    response = await auth_client.patch(_url(term.id), json={"term": "  To  Give In! "})

    assert response.status_code == 200
    assert response.json()["text"] == "To Give In!"
    assert response.json()["notes"] == "keep me"
    stored = await _stored(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.normalized_text) == ("To Give In!", "give in")


async def test_edit_text_raises_the_enrichment_revision_but_notes_do_not(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")

    await auth_client.patch(_url(term.id), json={"notes": "x"})
    await auth_client.patch(_url(term.id), json={"term": "give in"})

    stored = await _stored(db_session, term.id)
    assert stored is not None
    await db_session.refresh(stored)
    assert stored.enrichment_revision == 1


async def test_edit_changing_only_spelling_is_allowed(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "Give up")

    response = await auth_client.patch(_url(term.id), json={"term": "give up"})

    assert response.status_code == 200
    assert response.json()["text"] == "give up"


async def test_edit_colliding_with_other_term_is_rejected(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    other = await make_term(db_session, user, "Give In")
    term = await make_term(db_session, user, "give up")

    response = await auth_client.patch(_url(term.id), json={"term": "to give in", "notes": "x"})

    assert response.status_code == 409
    assert response.json() == {
        "detail": {
            "code": "term_conflict",
            "existing_term": {"id": str(other.id), "text": "Give In"},
        }
    }
    stored = await _stored(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.notes) == ("give up", None)


async def test_edit_collision_detected_only_at_commit_returns_conflict(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = await make_term(db_session, user, "give in")
    term = await make_term(db_session, user, "give up")
    # Sem o commit, o rollback do caso de uso desfaria também este setup (savepoint do teste).
    await db_session.commit()
    other_id, term_id = other.id, term.id  # o rollback do caso de uso expira os objetos
    real_find = update_term_module._find_by_normalized
    calls = 0

    async def find_missing_first_time(*args: Any) -> Term | None:
        # Simula a corrida: o outro termo surge entre a checagem e o commit.
        nonlocal calls
        calls += 1
        return None if calls == 1 else await real_find(*args)

    monkeypatch.setattr(update_term_module, "_find_by_normalized", find_missing_first_time)

    response = await auth_client.patch(_url(term_id), json={"term": "give in"})

    assert response.status_code == 409
    assert response.json()["detail"]["existing_term"] == {"id": str(other_id), "text": "give in"}
    stored = await _stored(db_session, term_id)
    assert stored is not None
    assert stored.normalized_text == "give up"


async def test_edit_may_reuse_other_users_text(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await make_term(db_session, other_user, "give in")
    term = await make_term(db_session, user, "give up")

    response = await auth_client.patch(_url(term.id), json={"term": "give in"})

    assert response.status_code == 200


async def test_edit_only_notes_keeps_text(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up", notes="old")

    response = await auth_client.patch(_url(term.id), json={"notes": "  new\nnotes  "})

    assert response.status_code == 200
    assert (response.json()["text"], response.json()["notes"]) == ("give up", "new\nnotes")


@pytest.mark.parametrize("notes", [None, "", "   "])
async def test_edit_clears_notes(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, notes: str | None
) -> None:
    term = await make_term(db_session, user, "give up", notes="old")

    response = await auth_client.patch(_url(term.id), json={"notes": notes})

    assert response.status_code == 200
    assert response.json()["notes"] is None


async def test_edit_with_empty_body_changes_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "Give up", notes="old")

    response = await auth_client.patch(_url(term.id), json={})

    assert response.status_code == 200
    assert (response.json()["text"], response.json()["notes"]) == ("Give up", "old")


@pytest.mark.parametrize(
    ("payload", "detail"),
    [
        ({"term": None}, {"code": "term_required", "field": "term"}),
        ({"term": "   "}, {"code": "term_required", "field": "term"}),
        ({"term": "!!!"}, {"code": "term_no_alnum", "field": "term"}),
        ({"term": "a" * (TERM_MAX + 1)}, {"code": "too_long", "field": "term", "max": TERM_MAX}),
        (
            {"notes": "a" * (NOTES_MAX + 1)},
            {"code": "too_long", "field": "notes", "max": NOTES_MAX},
        ),
    ],
)
async def test_edit_validation_errors(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    payload: dict[str, Any],
    detail: dict[str, Any],
) -> None:
    term = await make_term(db_session, user, "give up", notes="old")

    response = await auth_client.patch(_url(term.id), json=payload)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    stored = await _stored(db_session, term.id)
    assert stored is not None
    assert (stored.text, stored.notes) == ("give up", "old")


async def test_edit_requires_origin(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")

    response = await auth_client.patch(
        _url(term.id), json={"notes": "x"}, headers={"Origin": "https://evil.example"}
    )

    assert response.status_code == 403


# --- exclusão (RF-012) ---


async def test_delete_removes_term_and_occurrences(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up", occurrences=3)
    keep = await make_term(db_session, user, "keep", occurrences=1)

    response = await auth_client.delete(_url(term.id))

    assert response.status_code == 204
    assert response.content == b""
    assert await _stored(db_session, term.id) is None
    assert await _occurrence_count(db_session, term.id) == 0
    assert await _occurrence_count(db_session, keep.id) == 1
    assert (await auth_client.get(_url(term.id))).status_code == 404


# --- 404 e isolamento (RN-012) ---


async def _deleted_term_id(client: AsyncClient, db: AsyncSession, user: User) -> uuid.UUID:
    term = await make_term(db, user, "gone")
    assert (await client.delete(_url(term.id))).status_code == 204
    return term.id


@pytest.mark.parametrize("case", ["missing", "deleted", "other_user"])
@pytest.mark.parametrize(
    ("method", "payload"),
    [("GET", None), ("PATCH", {"notes": "x"}), ("DELETE", None)],
)
async def test_unknown_or_foreign_term_is_not_found(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    other_user: User,
    case: str,
    method: str,
    payload: dict[str, Any] | None,
) -> None:
    if case == "missing":
        term_id = uuid.uuid7()
    elif case == "deleted":
        term_id = await _deleted_term_id(auth_client, db_session, user)
    else:
        term_id = (await make_term(db_session, other_user, "foreign", notes="theirs")).id

    response = await auth_client.request(method, _url(term_id), json=payload)

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "term_not_found"}}
    if case == "other_user":
        stored = await _stored(db_session, term_id)
        assert stored is not None
        assert stored.notes == "theirs"


async def test_detail_requires_session(client: AsyncClient) -> None:
    response = await client.get(_url(uuid.uuid7()))

    assert response.status_code == 401


# --- enriquecimento no detalhe (RF-006, RF-009, RN-003, RN-005, RN-007, RN-011) ---


async def _ready_term(db: AsyncSession, user: User, text: str = "give up") -> Term:
    term = await make_term(db, user, text, occurrences=1, context_sentence="I gave up.")
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    await db.execute(
        Occurrence.__table__.update().where(Occurrence.term_id == term.id).values(sense_index=1)
    )
    db.add_all(
        [
            ExampleSentence(
                term_id=term.id,
                text=f"AI {i} {text}.",
                origin=SentenceOrigin.AI_GENERATED,
                position=i,
                created_at=T0,
            )
            for i in (1, 0)
        ]
        + [
            ExampleSentence(
                term_id=term.id,
                text="Mine.",
                translation_pt="Minha.",
                origin=SentenceOrigin.USER_WRITTEN,
                created_at=T0 - timedelta(days=1),
            )
        ]
    )
    await db.flush()
    return term


async def test_detail_of_ready_term_has_enrichment_sentences_and_senses(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _ready_term(db_session, user)

    body = (await auth_client.get(_url(term.id))).json()

    assert body["status"] == "ready"
    enrichment = body["enrichment"]
    assert (enrichment["edited_by_user"], enrichment["canonical_form"]) == (False, "give up")
    payload = enrichment["payload"]
    assert payload["register"] == "neutral"
    assert [s["translation_pt"] for s in payload["senses"]] == ["desistir", "largar"]
    assert set(payload) == {
        "canonical_form",
        "term_type",
        "pronunciation",
        "senses",
        "inflections",
        "speech_forms",
        "speech_level",
        "register",
        "cefr_level",
        "frequency",
        "collocations",
        "synonyms",
        "antonyms",
        "common_confusions",
    }
    # Frases da IA por posição; as próprias no fim, mesmo sendo mais antigas.
    assert [(s["text"], s["origin"]) for s in body["sentences"]] == [
        ("AI 0 give up.", "ai_generated"),
        ("AI 1 give up.", "ai_generated"),
        ("Mine.", "user_written"),
    ]
    assert body["sentences"][2]["translation_pt"] == "Minha."
    assert body["occurrences"][0]["sense_index"] == 1
    assert (body["merge_proposal"], body["new_context_pending"]) == (None, False)
    assert (body["spelling_corrected_from"], body["text_confirmed"]) == (None, False)


async def test_detail_of_pending_term_without_enrichment(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")

    body = (await auth_client.get(_url(term.id))).json()

    assert (body["status"], body["enrichment"], body["sentences"]) == ("pending", None, [])


async def test_detail_of_term_being_reprocessed_keeps_previous_enrichment(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _ready_term(db_session, user)
    term.status = TermStatus.PENDING
    term.new_context_pending = True
    await db_session.flush()

    body = (await auth_client.get(_url(term.id))).json()

    assert body["status"] == "pending"
    assert body["enrichment"]["canonical_form"] == "give up"
    assert body["new_context_pending"] is True


async def test_detail_shows_correction_and_confirmed_text(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _ready_term(db_session, user, "receive")
    term.spelling_corrected_from = "recieve"
    term.text_confirmed = True
    await db_session.flush()

    body = (await auth_client.get(_url(term.id))).json()

    assert (body["spelling_corrected_from"], body["text_confirmed"]) == ("recieve", True)


@pytest.mark.parametrize("target_edited", [False, True])
async def test_detail_shows_merge_proposal(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, target_edited: bool
) -> None:
    target = await make_term(db_session, user, "give up")
    await make_enrichment(db_session, target, edited=target_edited)
    term = await _ready_term(db_session, user, "gave up")
    term.merge_target_id = target.id
    await db_session.flush()

    body = (await auth_client.get(_url(term.id))).json()

    assert body["merge_proposal"] == {
        "id": str(target.id),
        "text": "give up",
        "target_edited": target_edited,
    }


async def test_merge_proposal_disappears_when_target_is_deleted(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    target = await make_term(db_session, user, "give up")
    term = await _ready_term(db_session, user, "gave up")
    term.merge_target_id = target.id
    await db_session.flush()

    assert (await auth_client.delete(_url(target.id))).status_code == 204
    body = (await auth_client.get(_url(term.id))).json()

    assert body["merge_proposal"] is None


# --- rodadas da prática (F-20, RF-016) ---


def _evaluation_with(verdicts: list[str]) -> dict[str, Any]:
    evaluation = evaluation_payload(len(verdicts))
    for assessment, verdict in zip(evaluation["terms"], verdicts, strict=True):
        assessment["verdict"] = verdict
        if verdict != "good":
            assessment["explanation_pt"] = "Explicação."
    return evaluation


async def test_detail_without_practice_has_no_rounds(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")

    body = (await auth_client.get(_url(term.id))).json()

    assert body["practice_rounds"] == []


async def test_detail_lists_practice_rounds_with_last_attempt_verdict(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")
    other = await make_term(db_session, user, "grumpy")
    older = await make_practice_round(db_session, user, [term], created_at=T0)
    await make_practice_attempt(
        db_session, older, text="Old", evaluation=_evaluation_with(["wrong"])
    )
    newer = await make_practice_round(
        db_session, user, [other, term], created_at=T0 + timedelta(days=1)
    )
    await make_practice_attempt(
        db_session,
        newer,
        text="First try",
        created_at=T0 + timedelta(days=1),
        evaluation=_evaluation_with(["good", "wrong"]),
    )
    await make_practice_attempt(
        db_session,
        newer,
        text="Second try",
        created_at=T0 + timedelta(days=1, minutes=2),
        evaluation=_evaluation_with(["wrong", "awkward"]),
    )
    unrelated = await make_practice_round(db_session, user, [other], created_at=T0)
    await make_practice_attempt(db_session, unrelated)

    body = (await auth_client.get(_url(term.id))).json()

    assert body["practice_rounds"] == [
        {
            "round_id": str(newer.id),
            "created_at": "2026-01-02T12:00:00Z",
            "last_text": "Second try",
            "verdict": "awkward",
        },
        {
            "round_id": str(older.id),
            "created_at": "2026-01-01T12:00:00Z",
            "last_text": "Old",
            "verdict": "wrong",
        },
    ]


async def test_detail_lists_at_most_20_practice_rounds(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "give up")
    rounds = []
    for n in range(21):
        practice_round = await make_practice_round(
            db_session, user, [term], created_at=T0 + timedelta(hours=n)
        )
        await make_practice_attempt(db_session, practice_round)
        rounds.append(practice_round)

    body = (await auth_client.get(_url(term.id))).json()

    assert [r["round_id"] for r in body["practice_rounds"]] == [
        str(r.id) for r in reversed(rounds[1:])
    ]


async def test_detail_ignores_practice_rounds_of_other_users(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    term = await make_term(db_session, user, "give up")
    foreign = await make_practice_round(db_session, other_user, [term])
    await make_practice_attempt(db_session, foreign)

    body = (await auth_client.get(_url(term.id))).json()

    assert body["practice_rounds"] == []


@pytest.mark.parametrize(
    ("status", "monthly", "block"),
    [
        (TermStatus.PENDING, "20", None),
        (TermStatus.PENDING, "0", "paused"),
        (TermStatus.ENRICHING, "0", None),
        (TermStatus.READY, "0", None),
    ],
)
async def test_ai_block_only_for_a_queued_term(
    auth_client: AsyncClient,
    db_session: AsyncSession,
    user: User,
    status: TermStatus,
    monthly: str,
    block: str | None,
) -> None:
    term = await make_term(db_session, user, "give up")
    term.status = status
    await make_service_limits(db_session, monthly)

    assert (await auth_client.get(_url(term.id))).json()["ai_block"] == block
