"""Caracteres sintetizados no mês e trava da franquia (RN-004, RN-007)."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import ProviderCallLog
from app.domain.audio import AudioConfig, month_start_utc
from app.domain.enrichment import ProviderOperation


async def month_characters(db: AsyncSession, now: datetime) -> int:
    """Soma de todos os usuários: a franquia é da conta do Google, não do usuário."""
    total = await db.scalar(
        select(func.coalesce(func.sum(ProviderCallLog.input_characters), 0)).where(
            ProviderCallLog.operation == ProviderOperation.SYNTHESIZE_SPEECH,
            ProviderCallLog.success.is_(True),
            ProviderCallLog.created_at >= month_start_utc(now),
        )
    )
    return int(total or 0)


async def free_tier_reached(db: AsyncSession, now: datetime, config: AudioConfig) -> bool:
    if not config.stop_at_free_tier:
        return False
    return await month_characters(db, now) >= config.free_chars_per_month
