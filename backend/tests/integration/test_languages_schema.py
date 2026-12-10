from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PracticeRound, Term, User, UserLanguage
from app.domain.languages import Language
from tests.factories import make_term, make_user_language

NOW = datetime(2026, 1, 1, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "lang@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def test_same_normalized_text_allowed_in_other_language(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_term(db_session, user, "give up")
    await make_term(db_session, user, "give up", language=Language.KO)


async def test_same_normalized_text_rejected_in_same_language(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_term(db_session, user, "give up", language=Language.KO)

    with pytest.raises(IntegrityError, match="uq_terms_user_id_language_normalized_text"):
        await make_term(db_session, user, "give up", language=Language.KO)


async def test_second_active_language_rejected(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.EN)

    with pytest.raises(IntegrityError, match="ux_user_languages_active"):
        await make_user_language(db_session, user, Language.KO)


async def test_active_language_allowed_for_different_users(db_session: AsyncSession) -> None:
    await make_user_language(db_session, await _user(db_session, "a@example.com"))
    await make_user_language(db_session, await _user(db_session, "b@example.com"))


async def test_several_inactive_languages_allowed(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user, Language.EN, active=False)
    await make_user_language(db_session, user, Language.KO, active=False)


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"cefr_level": "D1"}, "ck_user_languages_cefr_level"),
        ({"new_cards_per_day": 51}, "ck_user_languages_new_cards_per_day_range"),
        ({"reviews_per_day": 9}, "ck_user_languages_reviews_per_day_range"),
    ],
)
async def test_user_language_checks(
    db_session: AsyncSession, overrides: dict[str, Any], constraint: str
) -> None:
    user = await _user(db_session)

    with pytest.raises(IntegrityError, match=constraint):
        await make_user_language(db_session, user, **overrides)


async def test_language_checks_reject_unknown_code(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(
        UserLanguage(
            user_id=user.id,
            language="xx",
            cefr_level="A1",
            new_cards_per_day=10,
            reviews_per_day=100,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    with pytest.raises(IntegrityError, match="ck_user_languages_language"):
        await db_session.flush()


async def test_term_language_check(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(
        Term(user_id=user.id, language="xx", text="a", normalized_text="a", origin="manual")
    )
    with pytest.raises(IntegrityError, match="ck_terms_language"):
        await db_session.flush()


async def test_round_language_check(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(PracticeRound(user_id=user.id, language="xx", created_at=NOW))
    with pytest.raises(IntegrityError, match="ck_practice_rounds_language"):
        await db_session.flush()


async def test_term_and_round_have_no_default_language(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    db_session.add(Term(user_id=user.id, text="a", normalized_text="a", origin="manual"))
    with pytest.raises(IntegrityError, match="language"):
        await db_session.flush()
    await db_session.rollback()

    user = await _user(db_session)
    db_session.add(PracticeRound(user_id=user.id, created_at=NOW))
    with pytest.raises(IntegrityError, match="language"):
        await db_session.flush()


async def test_deleting_user_cascades_languages(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await make_user_language(db_session, user)

    await db_session.execute(delete(User).where(User.id == user.id))

    count = await db_session.scalar(
        select(func.count()).select_from(UserLanguage).where(UserLanguage.user_id == user.id)
    )
    assert count == 0
