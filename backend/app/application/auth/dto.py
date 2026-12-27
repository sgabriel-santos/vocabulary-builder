import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str
    time_zone: ZoneInfo


@dataclass(frozen=True)
class LoginResult:
    token: str
    expires_at: datetime
