from decimal import Decimal

from pydantic import BaseModel, Field

from app.domain.enrichment import CefrLevel
from app.domain.languages import Language

_TEXT_FIELD_MAX = 10_000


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


class SettingsResponse(BaseModel):
    """Valores em US$ como string decimal, sem perda de precisão."""

    language: LanguageSettingsResponse
    interests: str | None
    daily_cost_limit_usd: Decimal
    spent_today_usd: Decimal
    avg_cost_per_term_usd: Decimal | None
    desired_retention: Decimal
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool
    autoplay_sentence: bool
    sound_effects: bool


class SettingsUpdateRequest(BaseModel):
    # Texto livre e faixas sem validação aqui: a validação de negócio (com código de erro)
    # fica no domínio.
    language: LanguageSettingsUpdate
    interests: str | None = Field(default=None, max_length=_TEXT_FIELD_MAX)
    daily_cost_limit_usd: Decimal
    desired_retention: Decimal
    mastered_stability_days: int
    leech_lapses: int
    autoplay_term: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    autoplay_sentence: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
    sound_effects: bool | None = Field(default=None, description="Ausente mantém o valor salvo")
