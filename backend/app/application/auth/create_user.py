from sqlalchemy.ext.asyncio import AsyncSession

from app.application.accounts.signup import PasswordCredential, insert_account
from app.application.auth.dto import AuthenticatedUser
from app.application.auth.errors import UserAlreadyExists
from app.domain.auth import check_password, parse_email
from app.domain.languages import DEFAULT_LANGUAGE, DEFAULT_LANGUAGE_CEFR
from app.domain.time_zones import resolve_time_zone
from app.ports.clock import Clock
from app.ports.password_hasher import PasswordHasher


async def create_user(
    db: AsyncSession, hasher: PasswordHasher, clock: Clock, *, email: str, password: str
) -> AuthenticatedUser:
    """Conta criada pelo operador, na CLI: sem convite nem sessão."""
    email = parse_email(email)
    check_password(password)
    user_id = await insert_account(
        db,
        clock.now(),
        credential=PasswordCredential(hasher.hash(password)),
        email=email,
        language=DEFAULT_LANGUAGE,
        level=DEFAULT_LANGUAGE_CEFR,
    )
    if user_id is None:
        raise UserAlreadyExists(email)
    await db.commit()
    return AuthenticatedUser(id=user_id, email=email, time_zone=resolve_time_zone(None))
