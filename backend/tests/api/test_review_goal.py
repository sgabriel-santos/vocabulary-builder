"""Meta do dia e acertos na sessão (RN-003, RN-005, RN-006)."""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User, UserLanguage
from app.domain.languages import Language
from tests.api.test_study_days import MIN, SESSION, _card, _due, _grade, _undo
from tests.fakes.clock import FakeClock


async def _summary(client: AsyncClient, *, extend: bool = False) -> dict[str, Any]:
    response = await client.get(SESSION, params={"extend": extend})
    summary: dict[str, Any] = response.json()["summary"]
    return summary


def _goal(summary: dict[str, Any]) -> tuple[int, int, int, int]:
    goal = summary["goal"]
    return goal["done"], goal["total"], goal["remaining"], goal["beyond"]


def _answers(summary: dict[str, Any]) -> tuple[int, int]:
    return summary["answers_today"], summary["correct_today"]


async def test_again_then_good_counts_one_card_and_two_answers(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    card = await _card(db_session, user, "a", **_due(fake_clock.now()))

    first = await _grade(auth_client, card.id, 1, "again")
    assert _goal(first["session"]["summary"]) == (0, 1, 1, 0)
    fake_clock.advance(10 * MIN)
    second = await _grade(auth_client, card.id, 2)

    assert _goal(second["session"]["summary"]) == (1, 1, 0, 0)
    assert _answers(second["session"]["summary"]) == (2, 1)


async def test_extras_stay_out_of_the_goal_and_hold_new_cards(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await db_session.execute(
        update(UserLanguage).where(UserLanguage.user_id == user.id).values(reviews_per_day=10)
    )
    now = fake_clock.now()
    for i in range(11):
        await _card(db_session, user, f"due {i}", **_due(now))
    for _ in range(10):
        served = (await auth_client.get(SESSION)).json()["card"]
        await _grade(auth_client, served["card_id"], served["version"])
    before = await _summary(auth_client)
    assert _goal(before) == (10, 10, 0, 1)
    assert _goal(await _summary(auth_client, extend=True)) == (10, 10, 0, 1)

    async def _grade_extra() -> str:
        served = (await auth_client.get(SESSION, params={"extend": True})).json()["card"]
        graded = await _grade(auth_client, served["card_id"], served["version"], extend=True)
        review_id: str = graded["review_id"]
        return review_id

    review_id = await _grade_extra()
    after = await _summary(auth_client)
    assert _goal(after) == (10, 10, 0, 0)
    assert _answers(after) == (11, 11)

    await _undo(auth_client, review_id)
    assert await _summary(auth_client) == before

    # Sem revisões vencidas, só o extra já feito segura o novo (D6).
    review_id = await _grade_extra()
    await _card(db_session, user, "brand new", due_at=now, term_ready_at=now)
    normal = await _summary(auth_client)
    assert (normal["total"], normal["new"]) == (0, 0)
    assert (await _summary(auth_client, extend=True))["new"] == 1


async def test_goal_is_per_language_and_follows_suspension(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    await auth_client.post("/api/v1/languages", json={"language": "ko"})
    await auth_client.put("/api/v1/languages/active", json={"language": "en"})
    now = fake_clock.now()
    a = await _card(db_session, user, "a", **_due(now))
    b = await _card(db_session, user, "b", **_due(now))
    await _grade(auth_client, a.id, 1)
    assert _goal(await _summary(auth_client)) == (1, 2, 1, 0)

    response = await auth_client.patch(f"/api/v1/cards/{b.id}", json={"suspended": True})
    assert response.status_code == 200, response.text
    assert _goal(await _summary(auth_client)) == (1, 1, 0, 0)

    await auth_client.put("/api/v1/languages/active", json={"language": Language.KO.value})
    korean = await _summary(auth_client)
    assert (_goal(korean), _answers(korean)) == ((0, 0, 0, 0), (0, 0))
