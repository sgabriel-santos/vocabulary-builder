import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.languages.profile import get_active_language, studying_languages
from app.application.review.session import goal_remaining
from app.domain.languages import LANGUAGES, Language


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


async def get_languages_overview(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, tz: ZoneInfo
) -> LanguagesOverview:
    studying = await studying_languages(db, user_id)
    return LanguagesOverview(
        active=await get_active_language(db, user_id),
        studying=[
            StudyingLanguage(
                lang, LANGUAGES[lang].name_pt, await goal_remaining(db, user_id, lang, now, tz)
            )
            for lang in studying
        ],
        available=[
            (lang, spec.name_pt) for lang, spec in LANGUAGES.items() if lang not in studying
        ],
    )
