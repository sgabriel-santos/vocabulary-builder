"""Estado da conta para a decisão do aviso (RF-005 a RF-008). Só leitura."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ReminderSlot, StudyDay, Term
from app.application.languages.profile import get_active_language
from app.application.practice.draw import eligible_candidates
from app.application.review.session import goal_remaining
from app.domain.enrichment import BUSINESS_TZ
from app.domain.progress import summarize_streak
from app.domain.reminders import AccountState, NoticeKind, ReminderSchedule
from app.domain.review import business_date


async def load_account_state(
    db: AsyncSession, user_id: uuid.UUID, prefs: ReminderSchedule, now: datetime
) -> AccountState:
    today = business_date(now)
    days = set(await db.scalars(select(StudyDay.day).where(StudyDay.user_id == user_id)))
    first_term_at = await db.scalar(
        select(func.min(Term.created_at)).where(Term.user_id == user_id)
    )
    first_word_day = await db.scalar(
        select(func.min(ReminderSlot.day)).where(
            ReminderSlot.user_id == user_id,
            ReminderSlot.kind == NoticeKind.FIRST_WORD.value,
            ReminderSlot.created_at >= prefs.activated_at,
        )
    )
    kinds = await db.scalars(
        select(ReminderSlot.kind).where(
            ReminderSlot.user_id == user_id,
            ReminderSlot.day == today,
            ReminderSlot.kind.is_not(None),
        )
    )
    language = await get_active_language(db, user_id)
    return AccountState(
        today=today,
        studied_today=today in days,
        streak=summarize_streak(days, today).current,
        last_study_day=max((d for d in days if d <= today), default=None),
        first_term_day=None if first_term_at is None else business_date(first_term_at),
        activated_day=business_date(prefs.activated_at),
        first_word_day=first_word_day,
        kinds_today=frozenset(NoticeKind(k) for k in kinds if k is not None),
        cards=await goal_remaining(db, user_id, language, now, BUSINESS_TZ),
        can_practice=bool(await eligible_candidates(db, user_id, language)),
        language=language,
    )
