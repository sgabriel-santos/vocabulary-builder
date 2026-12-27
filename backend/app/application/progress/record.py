"""Gravar e desfazer o dia estudado (RN-001, RN-004).

Quem chama faz o `commit`: o dia entra na mesma transação da nota ou da tentativa.
"""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import StudyDay


async def record_activity(db: AsyncSession, user_id: uuid.UUID, day: date) -> None:
    # Upsert: notas simultâneas em dois aparelhos somam 2 sem violar a chave.
    await db.execute(
        insert(StudyDay)
        .values(user_id=user_id, day=day, activity_count=1)
        .on_conflict_do_update(
            index_elements=[StudyDay.user_id, StudyDay.day],
            set_={"activity_count": StudyDay.activity_count + 1},
        )
    )


async def release_activity(db: AsyncSession, user_id: uuid.UUID, day: date) -> None:
    """Retira uma atividade do dia; sem outra, o dia deixa de ser estudado."""
    study_day = await db.scalar(
        select(StudyDay)
        .where(StudyDay.user_id == user_id, StudyDay.day == day)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if study_day is None:
        return
    if study_day.activity_count > 1:
        study_day.activity_count -= 1
    else:
        await db.delete(study_day)
