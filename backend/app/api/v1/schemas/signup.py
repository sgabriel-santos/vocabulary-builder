from pydantic import BaseModel, Field

from app.domain.auth import MAX_PASSWORD_LENGTH
from app.domain.enrichment import CefrLevel
from app.domain.google_login import PendingStep
from app.domain.languages import Language
from app.domain.time_zones import TIME_ZONE_MAX

# Folga sobre os limites reais: a recusa vem do domínio, com código de erro.
_TEXT_FIELD_MAX = 10_000


class InviteCheckRequest(BaseModel):
    token: str = Field(max_length=_TEXT_FIELD_MAX)


class EmailCheckRequest(BaseModel):
    invite_token: str = Field(max_length=_TEXT_FIELD_MAX)
    email: str = Field(max_length=_TEXT_FIELD_MAX)


class FirstCourse(BaseModel):
    language: Language
    cefr_level: CefrLevel
    time_zone: str | None = Field(
        default=None, max_length=TIME_ZONE_MAX, description="Região desconhecida é ignorada"
    )


class SignupRequest(EmailCheckRequest, FirstCourse):
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class GoogleSignupRequest(FirstCourse):
    pass


class AuthOptionsResponse(BaseModel):
    google: bool


class GoogleStartRequest(BaseModel):
    invite_token: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    return_to: str | None = Field(
        default=None, max_length=_TEXT_FIELD_MAX, description="Caminho interno; outro é ignorado"
    )


class GoogleStartResponse(BaseModel):
    authorization_url: str


class GooglePendingResponse(BaseModel):
    step: PendingStep
    email: str


class GoogleLinkRequest(BaseModel):
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
