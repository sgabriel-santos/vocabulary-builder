from decimal import Decimal

from pydantic import BaseModel, Field

from app.domain.enrichment import CefrLevel

_TEXT_FIELD_MAX = 10_000


class SettingsResponse(BaseModel):
    """Valores em US$ como string decimal, sem perda de precisão."""

    cefr_level: CefrLevel
    interests: str | None
    daily_cost_limit_usd: Decimal
    spent_today_usd: Decimal
    avg_cost_per_term_usd: Decimal | None
    desired_retention: Decimal
    new_cards_per_day: int
    reviews_per_day: int
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool
    autoplay_sentence: bool


class SettingsUpdateRequest(BaseModel):
    # Texto livre e faixas sem validação aqui: a validação de negócio (com código de erro)
    # fica no domínio.
    cefr_level: str = Field(max_length=_TEXT_FIELD_MAX)
    interests: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    daily_cost_limit_usd: Decimal
    desired_retention: Decimal
    new_cards_per_day: int
    reviews_per_day: int
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    autoplay_sentence: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
