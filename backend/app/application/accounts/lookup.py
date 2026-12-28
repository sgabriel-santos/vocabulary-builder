from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import User
from app.application.accounts.errors import AccountNotFound
from app.domain.auth import normalize_email


async def find_account(db: AsyncSession, email: str, *, for_update: bool = False) -> User:
    query = select(User).where(User.email == normalize_email(email))
    if for_update:
        query = query.with_for_update()
    user = await db.scalar(query)
    if user is None:
        raise AccountNotFound(email)
    return user
