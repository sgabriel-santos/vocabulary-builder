"""`mastery_sql` (filtro da lista) concorda com `mastery()` (exibição) (RN-013)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Card, User
from app.application.review.cards import card_mastery, mastery_sql
from app.domain.review import Phase, ReviewSettings
from tests.factories import make_card, make_term

# (fase, reps, estabilidade, lapsos), cobrindo cada regra e as fronteiras dos limiares.
CASES: list[tuple[Phase, int, float | None, int]] = [
    (Phase.LEARNING, 0, None, 0),
    (Phase.LEARNING, 0, 80.0, 9),
    (Phase.LEARNING, 1, 0.4, 0),
    (Phase.LEARNING, 2, 60.0, 0),
    (Phase.RELEARNING, 5, 0.9, 1),
    (Phase.RELEARNING, 9, 75.0, 0),
    (Phase.RELEARNING, 9, 75.0, 6),
    (Phase.RELEARNING, 9, 2.0, 5),
    (Phase.REVIEW, 3, 59.99, 0),
    (Phase.REVIEW, 3, 60.0, 0),
    (Phase.REVIEW, 3, 60.0, 8),
    (Phase.REVIEW, 3, 12.0, 4),
    (Phase.REVIEW, 3, 12.0, 5),
    (Phase.REVIEW, 3, None, 0),
]
SETTINGS = [ReviewSettings(), ReviewSettings(mastered_stability_days=14, leech_lapses=2)]


async def test_sql_and_python_agree(db_session: AsyncSession) -> None:
    user = User(email="mastery@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    for i, (phase, reps, stability, lapses) in enumerate(CASES):
        term = await make_term(db_session, user, f"term {i}")
        await make_card(
            db_session, term, phase=phase, reps=reps, stability=stability, lapses=lapses
        )

    for settings in SETTINGS:
        rows = await db_session.execute(
            select(Card, mastery_sql(settings)).where(Card.user_id == user.id)
        )
        pairs = [(card_mastery(card, settings).value, sql) for card, sql in rows]
        assert len(pairs) == len(CASES)
        assert all(python == sql for python, sql in pairs), pairs
