from typing import Literal

from pydantic import BaseModel, Field

from app.domain.reminders import OfferKind, ReminderStatus

_TEXT_FIELD_MAX = 10_000


class RemindersResponse(BaseModel):
    status: ReminderStatus
    reminder_time: str
    offer: OfferKind | None
    first_word_available: bool
    next_reminder: Literal["today", "tomorrow"]
    time_zone: str
    vapid_public_key: str | None


class ReminderOfferRequest(BaseModel):
    offer: OfferKind


class PushDeviceRequest(BaseModel):
    # Formato sem validação aqui: o domínio devolve `invalid_push_subscription`.
    endpoint: str = Field(max_length=_TEXT_FIELD_MAX)
    p256dh: str = Field(max_length=_TEXT_FIELD_MAX)
    auth: str = Field(max_length=_TEXT_FIELD_MAX)
    activate: bool
