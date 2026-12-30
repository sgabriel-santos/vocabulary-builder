import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import UserSession
from app.application.auth.dto import LoginResult
from app.domain.auth import hash_token, session_expires_at


def open_session(
    db: AsyncSession, now: datetime, user_id: uuid.UUID, ttl: timedelta
) -> LoginResult:
    """Não faz commit: a sessão nasce junto com o que a originou."""
    token = secrets.token_urlsafe(32)
    expires_at = session_expires_at(now, ttl)
    db.add(
        UserSession(
            user_id=user_id,
            token_hash=hash_token(token),
            created_at=now,
            last_seen_at=now,
            expires_at=expires_at,
        )
    )
    return LoginResult(token=token, expires_at=expires_at)
