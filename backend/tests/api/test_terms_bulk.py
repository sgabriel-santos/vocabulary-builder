from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import Occurrence, Term, User
from app.application.terms import bulk_import
from app.domain.terms import BATCH_MAX_LINES, CONTEXT_MAX, TermOrigin
from tests.factories import make_term
from tests.fakes.clock import FakeClock

PREVIEW = "/api/v1/terms/bulk/preview"
CONFIRM = "/api/v1/terms/bulk"

SAMPLE = "\n".join(
    [
        "give up | I won't give up.",
        "",
        "break a leg",
        "Give Up!",
        "| sentence without term",
        "   ",
        "existing one | a | b",
    ]
)


async def _counts(db: AsyncSession) -> tuple[int, int]:
    terms = await db.scalar(select(func.count()).select_from(Term)) or 0
    occurrences = await db.scalar(select(func.count()).select_from(Occurrence)) or 0
    return terms, occurrences


async def _terms_by_normalized(db: AsyncSession, user: User) -> dict[str, Term]:
    rows = await db.scalars(
        select(Term).where(Term.user_id == user.id).execution_options(populate_existing=True)
    )
    return {t.normalized_text: t for t in rows}


async def test_preview_classifies_lines_without_saving(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "existing one")
    before = await _counts(db_session)

    response = await auth_client.post(PREVIEW, json={"text": SAMPLE})

    assert response.status_code == 200
    body = response.json()
    assert body["totals"] == {"new": 2, "existing": 2, "invalid": 1}
    lines: list[dict[str, Any]] = body["lines"]
    assert [
        (line["line_number"], line["status"], line["duplicate_in_batch"]) for line in lines
    ] == [
        (1, "new", False),
        (3, "new", False),
        (4, "existing", True),
        (5, "invalid", False),
        (7, "existing", False),
    ]
    assert lines[0] == {
        "line_number": 1,
        "term": "give up",
        "context_sentence": "I won't give up.",
        "status": "new",
        "duplicate_in_batch": False,
        "error": None,
    }
    assert lines[3]["term"] == ""
    assert lines[3]["error"] == {"code": "term_required", "field": "term", "max": None}
    assert lines[4]["context_sentence"] == "a | b"
    assert await _counts(db_session) == before


async def test_preview_reports_too_long_sentence(auth_client: AsyncClient) -> None:
    response = await auth_client.post(PREVIEW, json={"text": "word | " + "x" * (CONTEXT_MAX + 1)})

    [line] = response.json()["lines"]
    assert line["status"] == "invalid"
    assert line["error"] == {"code": "too_long", "field": "context_sentence", "max": CONTEXT_MAX}


async def test_confirm_imports_valid_lines(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, fake_clock: FakeClock
) -> None:
    existing = await make_term(db_session, user, "existing one", occurrences=1)
    preview = (await auth_client.post(PREVIEW, json={"text": SAMPLE})).json()["totals"]

    response = await auth_client.post(CONFIRM, json={"text": SAMPLE})

    assert response.status_code == 200
    summary = response.json()
    assert summary == {
        "terms_created": 2,
        "occurrences_added": 2,
        "lines_ignored": 1,
        "language": "en",
    }
    assert summary["terms_created"] == preview["new"]
    assert summary["occurrences_added"] == preview["existing"]
    assert summary["lines_ignored"] == preview["invalid"]

    terms = await _terms_by_normalized(db_session, user)
    assert set(terms) == {"give up", "break a leg", "existing one"}
    give_up = terms["give up"]
    assert (give_up.text, give_up.origin, give_up.status) == ("give up", "bulk_import", "pending")
    assert give_up.created_at == fake_clock.now()
    assert terms["existing one"].origin == "manual"

    give_up_occurrences = list(
        await db_session.scalars(
            select(Occurrence).where(Occurrence.term_id == give_up.id).order_by(Occurrence.id)
        )
    )
    assert [(o.original_text, o.context_sentence) for o in give_up_occurrences] == [
        ("give up", "I won't give up."),
        ("Give Up!", None),
    ]
    assert all(o.captured_at == fake_clock.now() for o in give_up_occurrences)
    existing_occurrences = await db_session.scalar(
        select(func.count()).select_from(Occurrence).where(Occurrence.term_id == existing.id)
    )
    assert existing_occurrences == 2


async def test_repeated_term_in_batch_creates_one_term(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    text = "give up\nto give up\nGIVE UP"

    preview = (await auth_client.post(PREVIEW, json={"text": text})).json()
    response = await auth_client.post(CONFIRM, json={"text": text})

    assert [line["duplicate_in_batch"] for line in preview["lines"]] == [False, True, True]
    assert response.json() == {
        "terms_created": 1,
        "occurrences_added": 2,
        "lines_ignored": 0,
        "language": "en",
    }
    terms = await _terms_by_normalized(db_session, user)
    assert list(terms) == ["give up"]
    assert terms["give up"].text == "give up"


async def test_term_created_between_preview_and_confirm(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    text = "give up\nbreak a leg"
    preview = (await auth_client.post(PREVIEW, json={"text": text})).json()
    assert preview["totals"]["new"] == 2

    await make_term(db_session, user, "give up")
    response = await auth_client.post(CONFIRM, json={"text": text})

    assert response.json() == {
        "terms_created": 1,
        "occurrences_added": 1,
        "lines_ignored": 0,
        "language": "en",
    }


@pytest.mark.parametrize("url", [PREVIEW, CONFIRM])
async def test_batch_too_large(auth_client: AsyncClient, url: str) -> None:
    text = "\n".join(f"term{i}" for i in range(BATCH_MAX_LINES + 1))

    response = await auth_client.post(url, json={"text": text})

    assert response.status_code == 422
    assert response.json() == {
        "detail": {"code": "batch_too_large", "field": "text", "max": BATCH_MAX_LINES}
    }


async def test_batch_at_limit_is_imported(
    auth_client: AsyncClient, db_session: AsyncSession
) -> None:
    text = "\n".join(f"term{i}" for i in range(BATCH_MAX_LINES))

    response = await auth_client.post(CONFIRM, json={"text": text})

    assert response.json()["terms_created"] == BATCH_MAX_LINES
    assert await _counts(db_session) == (BATCH_MAX_LINES, BATCH_MAX_LINES)


@pytest.mark.parametrize("text", ["!!!\n| sentence", "", "  \n\n"])
async def test_confirm_without_valid_lines(
    auth_client: AsyncClient, db_session: AsyncSession, text: str
) -> None:
    response = await auth_client.post(CONFIRM, json={"text": text})

    assert response.status_code == 422
    assert response.json() == {"detail": {"code": "no_valid_lines", "field": "text"}}
    assert await _counts(db_session) == (0, 0)


async def test_failure_midway_saves_nothing(
    auth_client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_insert = bulk_import.pg_insert

    def failing_insert(table: Any) -> Any:
        if table is Occurrence:
            raise RuntimeError("boom")
        return real_insert(table)

    monkeypatch.setattr(bulk_import, "pg_insert", failing_insert)

    with pytest.raises(RuntimeError, match="boom"):
        await auth_client.post(CONFIRM, json={"text": "give up\nbreak a leg"})

    assert await _counts(db_session) == (0, 0)


async def test_other_users_term_is_not_existing(
    auth_client: AsyncClient, db_session: AsyncSession, user: User, other_user: User
) -> None:
    await make_term(db_session, other_user, "give up", origin=TermOrigin.MANUAL)

    preview = (await auth_client.post(PREVIEW, json={"text": "give up"})).json()
    summary = (await auth_client.post(CONFIRM, json={"text": "give up"})).json()

    assert preview["lines"][0]["status"] == "new"
    assert summary["terms_created"] == 1
    assert "give up" in await _terms_by_normalized(db_session, user)


@pytest.mark.parametrize("url", [PREVIEW, CONFIRM])
async def test_bulk_requires_session(client: AsyncClient, url: str) -> None:
    response = await client.post(url, json={"text": "give up"})

    assert response.status_code == 401


async def test_preview_returns_batch_source_without_youtube_timestamp(
    auth_client: AsyncClient,
) -> None:
    response = await auth_client.post(
        PREVIEW,
        json={"text": "give up", "source_url": " https://www.youtube.com/watch?v=abc&t=754s "},
    )

    assert response.status_code == 200
    assert response.json()["source_url"] == "https://www.youtube.com/watch?v=abc"


async def test_preview_without_source_returns_null(auth_client: AsyncClient) -> None:
    response = await auth_client.post(PREVIEW, json={"text": "give up", "source_url": "  "})

    assert response.json()["source_url"] is None


async def test_confirm_applies_batch_source_to_every_occurrence(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    await make_term(db_session, user, "existing one")

    response = await auth_client.post(
        CONFIRM,
        json={
            "text": "give up | I won't give up.\nexisting one\n!!!",
            "source_url": "https://youtu.be/abc?t=3m",
        },
    )

    assert response.status_code == 200
    occurrences = list(await db_session.scalars(select(Occurrence)))
    assert sorted(o.original_text for o in occurrences) == ["existing one", "give up"]
    assert {(o.source_url, o.source_timestamp_seconds) for o in occurrences} == {
        ("https://youtu.be/abc", None)
    }


@pytest.mark.parametrize("url", [PREVIEW, CONFIRM])
async def test_invalid_batch_source_is_rejected(
    auth_client: AsyncClient, db_session: AsyncSession, url: str
) -> None:
    response = await auth_client.post(url, json={"text": "give up", "source_url": "youtu.be/abc"})

    assert response.status_code == 422
    assert response.json() == {"detail": {"code": "invalid_url", "field": "source_url"}}
    assert await _counts(db_session) == (0, 0)
