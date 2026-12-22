import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.languages.profile import get_active_language, studying_languages
from app.application.review.session import day_counters, review_candidates
from app.application.review.settings import get_review_settings
from app.domain.languages import LANGUAGES, Language
from app.domain.review import plan_session


@dataclass(frozen=True)
class StudyingLanguage:
    language: Language
    name: str
    due_count: int


@dataclass(frozen=True)
class LanguagesOverview:
    active: Language
    studying: list[StudyingLanguage]
    available: list[tuple[Language, str]]


async def _due_count(
    db: AsyncSession, user_id: uuid.UUID, language: Language, now: datetime
) -> int:
    settings = await get_review_settings(db, user_id, language)
    cards = await review_candidates(db, user_id, language)
    counters = await day_counters(db, user_id, now, language)
    plan = plan_session([c for _, c in cards.values()], counters, settings, now)
    return plan.summary.goal.remaining


async def get_languages_overview(
    db: AsyncSession, user_id: uuid.UUID, now: datetime
) -> LanguagesOverview:
    studying = await studying_languages(db, user_id)
    return LanguagesOverview(
        active=await get_active_language(db, user_id),
        studying=[
            StudyingLanguage(
                lang, LANGUAGES[lang].name_pt, await _due_count(db, user_id, lang, now)
            )
            for lang in studying
        ],
        available=[
            (lang, spec.name_pt) for lang, spec in LANGUAGES.items() if lang not in studying
        ],
    )
