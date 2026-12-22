"""API de idiomas: contadores, adicionar e trocar o ativo (F-21: RF-002, RF-003, RN-011)."""

from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User, UserLanguage
from app.domain.languages import Language
from app.domain.review import Phase
from tests.api.conftest import API_ORIGIN, USER_EMAIL, USER_PASSWORD
from tests.factories import make_card, make_enrichment, make_term
from tests.fakes.clock import FakeClock

LANGUAGES = "/api/v1/languages"
SESSION = "/api/v1/review/session"
_DUE_REVIEW: dict[str, Any] = {
    "phase": Phase.REVIEW,
    "stability": 5.0,
    "difficulty": 5.0,
    "reps": 3,
}


async def test_requires_login(client: AsyncClient) -> None:
    assert (await client.get(LANGUAGES)).status_code == 401
    assert (await client.post(LANGUAGES, json={"language": "ko"})).status_code == 401
    assert (await client.put(f"{LANGUAGES}/active", json={"language": "en"})).status_code == 401


async def test_new_user_studies_english(auth_client: AsyncClient) -> None:
    body = (await auth_client.get(LANGUAGES)).json()
    assert body == {
        "active": "en",
        "studying": [{"language": "en", "name": "Inglês", "due_count": 0}],
        "available": [{"language": "ko", "name": "Coreano"}],
    }


async def test_add_language_defaults_to_a1_and_activates(auth_client: AsyncClient) -> None:
    response = await auth_client.post(LANGUAGES, json={"language": "ko"})
    assert response.status_code == 201
    body = response.json()
    assert body["active"] == "ko"
    assert [s["language"] for s in body["studying"]] == ["en", "ko"]
    assert body["available"] == []
    settings = (await auth_client.get("/api/v1/settings")).json()
    assert settings["language"]["cefr_level"] == "A1"


async def test_add_language_with_level(auth_client: AsyncClient) -> None:
    response = await auth_client.post(LANGUAGES, json={"language": "ko", "cefr_level": "B2"})
    assert response.status_code == 201
    settings = (await auth_client.get("/api/v1/settings")).json()
    assert settings["language"]["cefr_level"] == "B2"


async def test_add_language_twice_is_conflict(auth_client: AsyncClient) -> None:
    await auth_client.post(LANGUAGES, json={"language": "ko"})
    response = await auth_client.post(LANGUAGES, json={"language": "ko"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "language_already_studied"


async def test_add_unknown_language(auth_client: AsyncClient) -> None:
    response = await auth_client.post(LANGUAGES, json={"language": "xx"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_language"
    assert response.json()["detail"]["field"] == "language"


async def test_add_language_invalid_level(auth_client: AsyncClient) -> None:
    response = await auth_client.post(LANGUAGES, json={"language": "ko", "cefr_level": "Z9"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_cefr"
    assert (await auth_client.get(LANGUAGES)).json()["available"] != []


async def test_switch_language(auth_client: AsyncClient) -> None:
    await auth_client.post(LANGUAGES, json={"language": "ko"})
    response = await auth_client.put(f"{LANGUAGES}/active", json={"language": "en"})
    assert response.status_code == 200
    assert response.json()["active"] == "en"
    again = await auth_client.put(f"{LANGUAGES}/active", json={"language": "en"})
    assert again.status_code == 200
    assert again.json()["active"] == "en"


async def test_switch_to_language_outside_profile(auth_client: AsyncClient) -> None:
    response = await auth_client.put(f"{LANGUAGES}/active", json={"language": "ko"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "language_not_studied"
    invalid = await auth_client.put(f"{LANGUAGES}/active", json={"language": "xx"})
    assert invalid.json()["detail"]["code"] == "invalid_language"


async def test_switch_is_visible_to_another_session(
    auth_client: AsyncClient, client: AsyncClient
) -> None:
    await auth_client.post(LANGUAGES, json={"language": "ko"})
    await auth_client.put(f"{LANGUAGES}/active", json={"language": "en"})
    other = AsyncClient(
        transport=client._transport,
        base_url=str(client.base_url),
        headers={"Origin": API_ORIGIN},
    )
    async with other:
        login: Any = await other.post(
            "/api/v1/auth/login", json={"email": USER_EMAIL, "password": USER_PASSWORD}
        )
        assert login.status_code == 204
        assert (await other.get(LANGUAGES)).json()["active"] == "en"
        await auth_client.put(f"{LANGUAGES}/active", json={"language": "ko"})
        assert (await other.get(LANGUAGES)).json()["active"] == "ko"


async def test_due_count_matches_session_total_per_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    await auth_client.post(LANGUAGES, json={"language": "ko"})
    # Limites diferentes por idioma: o contador tem de usar os do próprio idioma (RN-011).
    for language, limits in (("en", {"reviews_per_day": 10}), ("ko", {"new_cards_per_day": 1})):
        await db_session.execute(
            update(UserLanguage)
            .where(UserLanguage.user_id == user.id, UserLanguage.language == language)
            .values(**limits)
        )
    cards: list[tuple[str, Language, dict[str, Any]]] = [
        *((f"word {i}", Language.EN, {}) for i in range(2)),
        *((f"due {i}", Language.EN, _DUE_REVIEW) for i in range(11)),
        *((f"사과{i}", Language.KO, {}) for i in range(3)),
    ]
    for text, language, state in cards:
        term = await make_term(db_session, user, text, language=language)
        await make_enrichment(db_session, term)
        await make_card(db_session, term, **state)
    fake_clock.advance(timedelta(minutes=1))

    studying = {
        s["language"]: s["due_count"] for s in (await auth_client.get(LANGUAGES)).json()["studying"]
    }
    assert studying == {"en": 10, "ko": 1}
    assert (await auth_client.get(SESSION)).json()["summary"]["goal"]["remaining"] == studying["ko"]
    await auth_client.put(f"{LANGUAGES}/active", json={"language": "en"})
    assert (await auth_client.get(SESSION)).json()["summary"]["goal"]["remaining"] == studying["en"]


async def test_due_count_includes_card_that_returns_in_minutes(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    cards = []
    for text in ("again", "waiting"):
        term = await make_term(db_session, user, text)
        await make_enrichment(db_session, term)
        cards.append(await make_card(db_session, term, **_DUE_REVIEW))
    fake_clock.advance(timedelta(minutes=1))
    graded = await auth_client.post(
        f"/api/v1/cards/{cards[0].id}/reviews",
        json={"rating": "again", "duration_ms": 1000, "version": cards[0].version},
    )
    assert graded.status_code in (200, 201), graded.text

    # `total` omite o passo de minutos enquanto há outro cartão; o contador não pode omitir.
    assert (await auth_client.get(SESSION)).json()["summary"]["total"] == 1
    assert (await auth_client.get(LANGUAGES)).json()["studying"][0]["due_count"] == 2
