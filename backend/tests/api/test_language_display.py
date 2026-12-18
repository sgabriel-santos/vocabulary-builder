"""Definição exibida, pronúncia e campos por idioma na leitura e na edição (RF-009 a RF-012)."""

from typing import Any

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, TermEnrichment, User, UserLanguage
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import make_card, make_enrichment, make_term, make_user_language

TERMS = "/api/v1/terms"
SETTINGS = "/api/v1/settings"
SESSION = "/api/v1/review/session"
DRAWS = "/api/v1/practice/draws"
EN_DEF = "to stop trying"
PT_DEF = "parar de tentar"


async def _term(db: AsyncSession, user: User, text: str, **enrichment: Any) -> Term:
    language = Language.KO if any("가" <= c <= "힣" for c in text) else Language.EN
    term = await make_term(db, user, text, language=language)
    term.status = TermStatus.READY
    await make_enrichment(db, term, **enrichment)
    await db.flush()
    return term


async def _set_level(db: AsyncSession, user: User, level: str, language: Language) -> None:
    await db.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user.id, UserLanguage.language == language.value)
        .values(cefr_level=level)
    )


async def _detail(client: AsyncClient, term: Term) -> dict[str, Any]:
    body: dict[str, Any] = (await client.get(f"{TERMS}/{term.id}")).json()
    return body


async def test_displayed_definition_follows_the_level(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, "give up")

    a1 = (await _detail(auth_client, term))["enrichment"]["payload"]["senses"][0]
    await _set_level(db_session, user, "B1", Language.EN)
    b1 = (await _detail(auth_client, term))["enrichment"]["payload"]["senses"][0]

    assert (a1["definition"], a1["definition_pt"], a1["display_definition"]) == (
        EN_DEF,
        PT_DEF,
        PT_DEF,
    )
    assert (b1["definition"], b1["display_definition"]) == (EN_DEF, EN_DEF)


async def test_sense_without_portuguese_definition_shows_the_english_one(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, "give up")
    enrichment = await db_session.scalar(
        select(TermEnrichment).where(TermEnrichment.term_id == term.id)
    )
    assert enrichment is not None
    senses = [
        {k: v for k, v in s.items() if k != "definition_pt"} for s in enrichment.payload["senses"]
    ]
    enrichment.payload = {**enrichment.payload, "senses": senses}
    await db_session.flush()

    sense = (await _detail(auth_client, term))["enrichment"]["payload"]["senses"][0]

    assert (sense["definition_pt"], sense["display_definition"]) == (None, EN_DEF)


async def test_changing_the_level_through_settings_swaps_the_display(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await _term(db_session, user, "give up")
    settings = (await auth_client.get(SETTINGS)).json()
    language = settings["language"] | {"cefr_level": "B2"}
    body = {
        k: v for k, v in settings.items() if k not in ("spent_today_usd", "avg_cost_per_term_usd")
    }

    assert (await auth_client.put(SETTINGS, json=body | {"language": language})).status_code == 200

    sense = (await _detail(auth_client, term))["enrichment"]["payload"]["senses"][0]
    assert sense["display_definition"] == EN_DEF


async def test_english_and_korean_payload_fields(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, Language.KO, active=False)
    english = await _term(db_session, user, "give up", ipa_us="/ɡɪv ʌp/")  # noqa: RUF001
    korean = await _term(db_session, user, "먹다", speech_level="polite")

    en = (await _detail(auth_client, english))["enrichment"]["payload"]
    ko = (await _detail(auth_client, korean))["enrichment"]["payload"]

    assert en["pronunciation"] == "/ɡɪv ʌp/"  # noqa: RUF001
    assert (
        en["inflections"] is not None and en["speech_forms"] is None and en["speech_level"] is None
    )
    assert (ko["pronunciation"], ko["inflections"], ko["speech_level"]) == (
        "meokda",
        None,
        "polite",
    )
    assert ko["speech_forms"]["formal"] == "먹습니다"
    assert ko["speech_forms"]["formal_past"] == "먹었습니다"


async def test_korean_payload_from_before_speech_forms_has_none(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, Language.KO, active=False)
    korean = await _term(db_session, user, "먹다", speech_forms=None)
    enrichment = await db_session.scalar(
        select(TermEnrichment).where(TermEnrichment.term_id == korean.id)
    )
    assert enrichment is not None
    enrichment.payload = {
        **enrichment.payload,
        "conjugations": {"dictionary": "먹다", "present_polite": "먹어요"},
    }
    await db_session.flush()

    ko = (await _detail(auth_client, korean))["enrichment"]["payload"]

    assert ko["speech_forms"] is None
    assert "conjugations" not in ko


async def test_review_card_of_a_korean_term_has_romanization_and_speech_level(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await db_session.execute(
        update(UserLanguage)
        .where(UserLanguage.user_id == user.id, UserLanguage.language == "en")
        .values(active=False)
    )
    await make_user_language(db_session, user, Language.KO, active=True)
    korean = await _term(db_session, user, "먹다", speech_level="honorific")
    await make_card(db_session, korean)

    card = (await auth_client.get(SESSION)).json()["card"]["exercise"]

    assert card["term"]["language"] == "ko"
    assert card["term"]["pronunciation"] == "meokda"
    assert card["term"]["speech_level"] == "honorific"
    assert card["term"]["speech_forms"] == {
        "informal": "먹어",
        "polite": "먹어요",
        "formal": "먹습니다",
    }
    assert card["front"] is None or "pronunciation" not in card["front"]
    assert card["back"]["senses"][0]["definition"] == "pôr comida na boca e engolir"


async def test_patch_pronunciation_writes_romanization_for_korean(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, Language.KO, active=False)
    korean = await _term(db_session, user, "먹다")

    response = await auth_client.patch(
        f"{TERMS}/{korean.id}/enrichment",
        json={"pronunciation": "meok-da", "senses": [{"index": 0, "definition_pt": "ingerir"}]},
    )

    payload = response.json()["enrichment"]["payload"]
    assert payload["pronunciation"] == "meok-da"
    assert payload["senses"][0]["definition_pt"] == "ingerir"


async def test_patch_phrasal_verb_on_korean_is_rejected(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_user_language(db_session, user, Language.KO, active=False)
    korean = await _term(db_session, user, "먹다")

    response = await auth_client.patch(
        f"{TERMS}/{korean.id}/enrichment", json={"term_type": "phrasal_verb"}
    )

    assert response.status_code == 422
    assert response.json() == {"detail": {"code": "invalid_term_type", "field": "term_type"}}
