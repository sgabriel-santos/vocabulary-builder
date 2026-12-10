"""Termos recortados pelo idioma ativo (F-21: RF-005, RF-006, RN-001, RN-002)."""

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Term, User
from app.application.languages.profile import add_language, switch_language
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import make_term
from tests.fakes.clock import FakeClock

TERMS = "/api/v1/terms"


async def _study_korean(db: AsyncSession, clock: FakeClock, user: User) -> None:
    await add_language(db, clock, user.id, Language.KO, CefrLevel.A1)


async def _terms(db: AsyncSession, user: User) -> list[Term]:
    return list(await db.scalars(select(Term).where(Term.user_id == user.id).order_by(Term.id)))


async def test_capture_goes_to_active_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    await _study_korean(db_session, fake_clock, user)

    response = await auth_client.post(TERMS, json={"term": "안녕"})

    assert response.status_code == 201
    assert response.json()["language"] == "ko"
    [term] = await _terms(db_session, user)
    assert term.language == "ko"


async def test_same_text_in_two_languages_makes_two_terms(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    first = await auth_client.post(TERMS, json={"term": "ok"})
    await _study_korean(db_session, fake_clock, user)
    second = await auth_client.post(TERMS, json={"term": "ok"})
    again = await auth_client.post(TERMS, json={"term": "ok"})

    assert first.json()["language"] == "en" and second.json()["language"] == "ko"
    assert second.json()["created"] is True and again.json()["created"] is False
    assert again.json()["term"]["id"] == second.json()["term"]["id"]
    assert {t.language for t in await _terms(db_session, user)} == {"en", "ko"}


async def test_bulk_preview_and_confirm_use_active_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    await make_term(db_session, user, "ok")
    await _study_korean(db_session, fake_clock, user)

    preview = await auth_client.post(f"{TERMS}/bulk/preview", json={"text": "ok"})
    assert preview.json()["language"] == "ko"
    assert preview.json()["totals"] == {"new": 1, "existing": 0, "invalid": 0}

    summary = await auth_client.post(f"{TERMS}/bulk", json={"text": "ok"})
    assert summary.json()["language"] == "ko"
    assert summary.json()["terms_created"] == 1

    await switch_language(db_session, fake_clock, user.id, Language.EN)
    preview = await auth_client.post(f"{TERMS}/bulk/preview", json={"text": "ok"})
    assert preview.json()["totals"]["existing"] == 1


async def test_list_shows_only_active_language_and_detail_works_for_any(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    english = await make_term(db_session, user, "give up")
    korean = await make_term(db_session, user, "안녕", language=Language.KO)
    await _study_korean(db_session, fake_clock, user)

    listed = await auth_client.get(TERMS, params={"q": "give"})
    assert listed.json()["total"] == 0
    listed = await auth_client.get(TERMS)
    assert [i["id"] for i in listed.json()["items"]] == [str(korean.id)]

    detail = await auth_client.get(f"{TERMS}/{english.id}")
    assert (detail.status_code, detail.json()["language"]) == (200, "en")


async def test_failed_count_and_status_filter_use_active_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    english = await make_term(db_session, user, "give up")
    korean = await make_term(db_session, user, "안녕", language=Language.KO)
    english.status = korean.status = TermStatus.FAILED
    await db_session.flush()
    await _study_korean(db_session, fake_clock, user)

    listed = (await auth_client.get(TERMS)).json()
    failed = (await auth_client.get(TERMS, params={"status": "failed"})).json()

    assert listed["failed_count"] == 1
    assert [i["id"] for i in failed["items"]] == [str(korean.id)]


async def test_patch_text_does_not_collide_across_languages(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "ok", language=Language.KO)
    term = await make_term(db_session, user, "okay")

    response = await auth_client.patch(f"{TERMS}/{term.id}", json={"term": "ok"})

    assert response.status_code == 200
    assert (response.json()["text"], response.json()["language"]) == ("ok", "en")


async def test_merge_with_target_of_other_language_is_no_merge_proposal(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    absorbed = await make_term(db_session, user, "gave up")
    target = await make_term(db_session, user, "give up", language=Language.KO)
    absorbed.merge_target_id = target.id
    await db_session.flush()

    response = await auth_client.post(
        f"{TERMS}/{absorbed.id}/merge", json={"target_id": str(target.id), "target_text": "give up"}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "no_merge_proposal"


async def test_reprocess_failed_only_active_language(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    english = await make_term(db_session, user, "give up")
    korean = await make_term(db_session, user, "안녕", language=Language.KO)
    for term in (english, korean):
        term.status = TermStatus.FAILED
    await db_session.flush()
    await _study_korean(db_session, fake_clock, user)

    response = await auth_client.post(f"{TERMS}/reprocess-failed")

    assert response.json() == {"requeued": 1}
    await db_session.refresh(english)
    await db_session.refresh(korean)
    assert (english.status, korean.status) == (TermStatus.FAILED, TermStatus.PENDING)
    assert await db_session.scalar(select(func.count()).select_from(Term)) == 2
