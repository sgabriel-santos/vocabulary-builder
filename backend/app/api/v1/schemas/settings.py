from decimal import Decimal

from pydantic import BaseModel, Field

from app.domain.ai_limits import AiBlock
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language

_TEXT_FIELD_MAX = 10_000
_TOPICS_MAX = 100
_REMINDER_TIME_PATTERN = r"^((0[6-9]|1[0-9]|20):(00|30)|21:00)$"


class LanguageSettingsResponse(BaseModel):
    language: Language
    name: str
    cefr_level: CefrLevel
    new_cards_per_day: int
    reviews_per_day: int


class LanguageSettingsUpdate(BaseModel):
    # Sem validação de faixa aqui: o domínio devolve o código de erro.
    language: str = Field(max_length=_TEXT_FIELD_MAX)
    cefr_level: str = Field(max_length=_TEXT_FIELD_MAX)
    new_cards_per_day: int
    reviews_per_day: int


class AiUsageResponse(BaseModel):
    """`percent` é nulo com a IA em pausa."""

    block: AiBlock | None
    percent: int | None


class SettingsResponse(BaseModel):
    """Valores em US$ como string decimal, sem perda de precisão."""

    language: LanguageSettingsResponse
    interests: str | None
    interest_topics: list[str]
    ai_usage: AiUsageResponse
    daily_cost_limit_usd: Decimal
    spent_today_usd: Decimal
    avg_cost_per_term_usd: Decimal | None
    desired_retention: Decimal
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool
    autoplay_sentence: bool
    sound_effects: bool
    reminders_enabled: bool
    reminder_time: str


class SettingsUpdateRequest(BaseModel):
    # Texto livre e faixas sem validação aqui: a validação de negócio (com código de erro)
    # fica no domínio.
    language: LanguageSettingsUpdate
    interests: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    interest_topics: list[str] | None = Field(
        default=None, max_length=_TOPICS_MAX, description="Ausente mantém o valor salvo"
    )
    daily_cost_limit_usd: Decimal | None = Field(
        default=None, description="Ignorado: o limite só muda pela CLI"
    )
    desired_retention: Decimal
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    autoplay_sentence: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    sound_effects: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    reminders_enabled: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    reminder_time: str | None = Field(
        default=None,
        pattern=_REMINDER_TIME_PATTERN,
        description="HH:MM, de 06:00 a 21:00 em meias horas; ausente mantém o valor salvo",
    )
