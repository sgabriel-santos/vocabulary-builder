from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.domain.terms import NOTES_MAX

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "terms@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


def _term(user: User, normalized: str = "give up", **overrides: Any) -> Term:
    fields: dict[str, Any] = {
        "user_id": user.id,
        "language": "en",
        "text": normalized,
        "normalized_text": normalized,
        "origin": "manual",
    }
    return Term(**(fields | overrides))


async def test_term_status_defaults_to_pending(db_session: AsyncSession) -> None:
    term = _term(await _user(db_session))
    db_session.add(term)
    await db_session.flush()
    await db_session.refresh(term)

    assert term.status == "pending"
    assert term.term_type is None


async def test_normalized_text_is_unique_per_user(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(_term(user, text="Give up"))
    await db_session.flush()
    db_session.add(_term(user, text="give up!"))

    with pytest.raises(IntegrityError, match="uq_terms_user_id_language_normalized_text"):
        await db_session.flush()


async def test_same_normalized_text_allowed_for_different_users(db_session: AsyncSession) -> None:
    db_session.add(_term(await _user(db_session, "a@example.com")))
    db_session.add(_term(await _user(db_session, "b@example.com")))
    await db_session.flush()


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"status": "archived"}, "ck_terms_status"),
        ({"origin": "unknown"}, "ck_terms_origin"),
        ({"term_type": "noun"}, "ck_terms_term_type"),
        ({"notes": "x" * (NOTES_MAX + 1)}, "ck_terms_notes_length"),
    ],
)
async def test_term_check_constraints(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    db_session.add(_term(await _user(db_session), **overrides))

    with pytest.raises(IntegrityError, match=constraint):
        await db_session.flush()


async def test_term_accepts_notes_at_limit(db_session: AsyncSession) -> None:
    db_session.add(_term(await _user(db_session), notes="x" * NOTES_MAX))
    await db_session.flush()


async def test_occurrence_timestamp_must_be_non_negative(db_session: AsyncSession) -> None:
    term = _term(await _user(db_session))
    db_session.add(term)
    await db_session.flush()
    db_session.add(
        Occurrence(
            term_id=term.id, original_text="give up", source_timestamp_seconds=-1, captured_at=NOW
        )
    )

    with pytest.raises(IntegrityError, match="ck_occurrences_source_timestamp_non_negative"):
        await db_session.flush()


async def _count_occurrences(db: AsyncSession, term_id: Any) -> int | None:
    return await db.scalar(
        select(func.count()).select_from(Occurrence).where(Occurrence.term_id == term_id)
    )


async def test_deleting_term_cascades_occurrences(db_session: AsyncSession) -> None:
    term = _term(await _user(db_session))
    db_session.add(term)
    await db_session.flush()
    db_session.add_all(
        [Occurrence(term_id=term.id, original_text="give up", captured_at=NOW) for _ in range(2)]
    )
    await db_session.flush()

    await db_session.execute(delete(Term).where(Term.id == term.id))

    assert await _count_occurrences(db_session, term.id) == 0


async def test_deleting_user_cascades_terms_and_occurrences(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = _term(user)
    db_session.add(term)
    await db_session.flush()
    db_session.add(Occurrence(term_id=term.id, original_text="give up", captured_at=NOW))
    await db_session.flush()

    await db_session.execute(delete(User).where(User.id == user.id))

    terms = await db_session.scalar(
        select(func.count()).select_from(Term).where(Term.user_id == user.id)
    )
    assert terms == 0
    assert await _count_occurrences(db_session, term.id) == 0
